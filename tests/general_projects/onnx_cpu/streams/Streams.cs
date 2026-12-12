using System.Diagnostics;
using System.IO.Compression;

// 实验工具只读工作目录中的固定文件，只写单一新文件；不解析归档路径或启动载荷。
static class Streams
{
    const int Block = 4 << 20, Step = 128 << 10, MaxFrame = Block + (64 << 10);
    const long Limit = 1L << 30;
    static ReadOnlySpan<byte> Magic => "LABBR001"u8;
    static long Now => Stopwatch.GetTimestamp();
    static long write, decode, rawLength;
    static int Count => checked((int)((rawLength + Block - 1) / Block));
    static int Length(int i) => (int)Math.Min(Block, rawLength - i * (long)Block);
    static void Check(bool ok)
    {
        if (!ok) throw new InvalidDataException();
    }

    // 仅记录源文件调用时间。B 只有一个生产者在读；D 工作者只读各自的内存。
    sealed class Source(string path) : Stream
    {
        readonly FileStream input = File.OpenRead(path);
        public long Time, Bytes;
        public override int Read(byte[] data, int start, int n) => Read(data.AsSpan(start, n));
        public override int Read(Span<byte> data)
        {
            long t = Now;
            int n = input.Read(data[..Math.Min(data.Length, Step)]);
            Time += Now - t;
            Bytes += n;
            return n;
        }
        protected override void Dispose(bool disposing) { if (disposing) input.Dispose(); base.Dispose(disposing); }
        public override bool CanRead => true;
        public override bool CanWrite => false;
        public override bool CanSeek => false;
        public override long Length => input.Length;
        public override long Position { get => input.Position; set => throw new NotSupportedException(); }
        public override void Flush() { }
        public override long Seek(long n, SeekOrigin o) => throw new NotSupportedException();
        public override void SetLength(long n) => throw new NotSupportedException();
        public override void Write(byte[] a, int i, int n) => throw new NotSupportedException();
    }

    static void Pack()
    {
        using var input = File.OpenRead("payload.raw");
        using var file = File.Open("blocks.br", FileMode.CreateNew, FileAccess.Write, FileShare.None);
        using var output = new BinaryWriter(file);
        output.Write(Magic);
        output.Write(rawLength);
        output.Write(Count);
        byte[] raw = new byte[Block], coded = new byte[MaxFrame];
        for (int i = 0; i < Count; i++)
        {
            int n = Length(i);
            input.ReadExactly(raw.AsSpan(0, n));
            Check(BrotliEncoder.TryCompress(raw.AsSpan(0, n), coded, out int bytes, quality: 6, window: 22));
            output.Write(i);
            output.Write(n);
            output.Write(bytes);
            output.Write(coded, 0, bytes);
        }
        Check(input.ReadByte() == -1);
    }

    static void Emit(Stream output, byte[] block, int n)
    {
        long t = Now;
        for (int j = 0; j < n; j += Step)
            output.Write(block, j, Math.Min(n - j, Step));
        write += Now - t;
    }

    static void Fill(Stream stream, byte[] block, int n, bool last)
    {
        long t = Now;
        for (int j = 0; j < n; j += Step)
            stream.ReadExactly(block.AsSpan(j, Math.Min(n - j, Step)));
        if (last) Check(stream.ReadByte() == -1);
        Interlocked.Add(ref decode, Now - t);
    }

    static void Single(Source input, Stream output, bool pipeline)
    {
        using var stream = new DecodedPayloadStream(input);
        byte[] current = new byte[Block], next = new byte[Block];
        Fill(stream, current, Length(0), Count == 1);
        for (int i = 0; i < Count; i++)
        {
            int j = i + 1;
            if (pipeline && j < Count)
            {
                var job = Task.Run(() => Fill(stream, next, Length(j), j + 1 == Count));
                try { Emit(output, current, Length(i)); }
                finally { job.GetAwaiter().GetResult(); }
            }
            else
            {
                Emit(output, current, Length(i));
                if (j < Count) Fill(stream, next, Length(j), j + 1 == Count);
            }
            (current, next) = (next, current);
        }
        decode -= input.Time;
    }

    sealed class Slot
    {
        readonly byte[] coded = new byte[MaxFrame];
        readonly byte[] raw = new byte[Block];
        int n, bytes;
        internal void Receive(BinaryReader reader, int index)
        {
            Check(reader.ReadInt32() == index);
            n = reader.ReadInt32();
            bytes = reader.ReadInt32();
            Check(n == Length(index) && bytes > 0 && bytes <= MaxFrame);
            reader.BaseStream.ReadExactly(coded.AsSpan(0, bytes));
        }
        internal void Expand()
        {
            using var data = new MemoryStream(coded, 0, bytes, false);
            using var frame = new DecodedPayloadStream(data);
            Fill(frame, raw, n, true);
        }
        internal void Commit(Stream output) => Emit(output, raw, n);
    }

    static void Chunks(Stream input, Stream output, bool parallel)
    {
        using var reader = new BinaryReader(input, System.Text.Encoding.UTF8, leaveOpen: true);
        Check(reader.ReadBytes(8).AsSpan().SequenceEqual(Magic));
        Check(reader.ReadInt64() == rawLength && reader.ReadInt32() == Count);
        var a = new Slot();
        var b = new Slot();
        var options = new ParallelOptions { MaxDegreeOfParallelism = 2 };
        for (int i = 0; i < Count; i += 2)
        {
            bool two = i + 1 < Count;
            a.Receive(reader, i);
            if (two) b.Receive(reader, i + 1);
            if (two && parallel) Parallel.Invoke(options, a.Expand, b.Expand);
            else { a.Expand(); if (two) b.Expand(); }
            a.Commit(output);
            if (two) b.Commit(output);
        }
        Check(input.ReadByte() == -1);
    }

    static void Compare()
    {
        using var raw = File.OpenRead("payload.raw");
        using var actual = File.OpenRead("decoded.bin");
        byte[] a = new byte[Step], b = new byte[Step];
        int n;
        while ((n = raw.Read(a)) != 0)
        {
            actual.ReadExactly(b.AsSpan(0, n));
            Check(a.AsSpan(0, n).SequenceEqual(b.AsSpan(0, n)));
        }
        Check(actual.ReadByte() == -1);
    }

    static int Main(string[] args)
    {
        try
        {
            rawLength = new FileInfo("payload.raw").Length;
            Check(Stopwatch.Frequency == 1_000_000_000 && rawLength is > 0 and <= Limit);
            if (args is ["pack"]) { Pack(); return 0; }
            if (args is not ["A" or "B" or "C" or "D"]) return 2;
            string arm = args[0];
            bool single = arm is "A" or "B";
            using var process = Process.GetCurrentProcess();
            long cpu = process.TotalProcessorTime.Ticks;
            long t = Now;
            long inputTime, inputBytes;
            using (var source = new Source(single ? "payload.br" : "blocks.br"))
            using (var output = File.Open("decoded.bin", FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                Check(source.Length is > 0 and <= Limit + (32 << 20));
                if (single) Single(source, output, arm == "B");
                else Chunks(source, output, arm == "D");
                inputTime = source.Time;
                inputBytes = source.Bytes;
                Check(inputBytes == source.Length && output.Position == rawLength);
            }
            long elapsed = Now - t;
            process.Refresh();
            long processNs = (process.TotalProcessorTime.Ticks - cpu) * 100;
            process.Refresh();
            long peak = process.PeakWorkingSet64;
            Compare(); // 计算窗口外逐字检查，失败不出任何计时。
            Console.WriteLine($"{elapsed} {processNs} {peak} {inputTime} {decode} {write} {inputBytes} {rawLength} {Environment.ProcessorCount}");
            return 0;
        }
        catch (Exception e) when (Rejected(e))
        {
            Console.Error.WriteLine("INVALID");
            return 7;
        }
    }

    static bool Rejected(Exception e) => e is InvalidDataException or EndOfStreamException ||
        (e is AggregateException group && group.InnerExceptions.Count > 0 && group.InnerExceptions.All(Rejected));
}

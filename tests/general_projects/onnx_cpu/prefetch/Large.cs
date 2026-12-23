using System.IO.Compression;
using System.Text;

static class Large
{
    const int Min = 8 << 20;
    static readonly byte[] body = new byte[Min + 1];

    static byte[] Archive()
    {
        new Random(88).NextBytes(body.AsSpan(0, 1024));
        using var stream = new MemoryStream();
        using var w = new BinaryWriter(stream);
        void Name(string s) { w.Write(s.Length); w.Write(Encoding.ASCII.GetBytes(s)); }
        w.Write("RYUPYOF1"u8);
        Name("app");
        int[] sizes = [Min - 1, Min, 0, Min + 1, 1];
        w.Write(sizes.Length);
        foreach (int n in sizes)
        {
            Name(n == Min ? "app" : n.ToString());
            w.Write((byte)1); w.Write(0x1c0); w.Write((ulong)n);
            w.Write(body, 0, n);
        }
        w.Write("ENDOF001"u8);
        return stream.ToArray();
    }
    static byte[] Compress(ReadOnlySpan<byte> raw)
    {
        using var s = new MemoryStream();
        using (var br = new BrotliStream(s, CompressionLevel.Fastest, true)) br.Write(raw);
        return s.ToArray();
    }
    static void Check(byte[] frame, Type? type = null, int cancel = 0)
    {
        int calls = 0;
        string root = Directory.CreateTempSubdirectory("prefetch-").FullName;
        try
        {
            using var source = new MemoryStream(frame);
            string path = Payload.Extract(source, root, () => ++calls == cancel);
            if (type != null || path != Path.Combine(root, "app")) throw new Exception("unexpected success");
            foreach (int n in new[] { Min - 1, Min, 0, Min + 1, 1 })
            {
                var bytes = File.ReadAllBytes(n == Min ? path : Path.Combine(root, n.ToString()));
                if (!body.AsSpan(0, n).SequenceEqual(bytes)) throw new Exception("crossed boundary");
            }
        }
        catch (Exception ex) when (type == ex.GetType()) { }
        finally { Directory.Delete(root, true); }
    }
    static void Main()
    {
        var raw = Archive();
        var frame = Compress(raw);
        Check(frame);
        Check(frame, typeof(OperationCanceledException), 80);
        Check(Compress(raw.AsSpan(0, 2 * Min - 500)), typeof(EndOfStreamException));
        Check(frame[..^1], typeof(EndOfStreamException));
        Check([.. frame, 0], typeof(InvalidDataException));
        Check(Compress([.. raw, 0]), typeof(InvalidDataException));
        Console.Write("large ok");
#if PIPE
        Fault.Test();
        Console.Write("; joined faults ok");
#endif
    }
}

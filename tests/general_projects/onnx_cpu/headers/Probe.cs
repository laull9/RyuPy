// 测试工程分别携带未经改写的基线和临时的候选 Payload.cs，逐项比较结果与异常。
using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;

internal static class Probe
{
    private sealed class SplitInput(byte[] data, int first, int cap) : MemoryStream(data)
    {
        public override int Read(byte[] buffer, int offset, int count)
        {
            int limit = Position == 0 && first > 0 ? first : cap;
            return base.Read(buffer, offset, Math.Min(count, limit));
        }
    }

    private static (byte[] bytes, int boundary) Compress(byte[] raw, int split = 0)
    {
        using var compressed = new MemoryStream();
        int boundary = 0;
        using (var output = new BrotliStream(compressed, CompressionMode.Compress, true))
        {
            if (split > 0)
            {
                output.Write(raw.AsSpan(0, split));
                output.Flush();
                boundary = (int)compressed.Length;
            }
            output.Write(raw.AsSpan(split));
        }
        return (compressed.ToArray(), boundary);
    }

    private static void Main()
    {
        using var raw = new MemoryStream();
        using var writer = new BinaryWriter(raw, Encoding.UTF8, true);
        void Text(string text)
        {
            byte[] data = Encoding.UTF8.GetBytes(text);
            writer.Write(data.Length);
            writer.Write(data);
        }
        const string file = "子目录/program";
        writer.Write("RYUPYOF1"u8);
        Text(file);
        writer.Write(2u);
        Text("子目录");
        int directory = (int)raw.Position;
        writer.Write((byte)0); writer.Write(0x1c0u); writer.Write(0UL);
        Text(file);
        int header = (int)raw.Position;
        var data = new byte[513];
        new Random(9218).NextBytes(data);
        writer.Write((byte)1); writer.Write(0x1edu); writer.Write((ulong)data.Length);
        writer.Write(data);
        writer.Write("ENDOF001"u8);
        byte[] valid = raw.ToArray();
        var proof = new StringBuilder();
        int checks = 0;
        void Test((byte[] bytes, int boundary) input, Type? expected = null,
                  int cap = int.MaxValue, int stop = 0)
        {
            int calls = 0;
            using var source = new SplitInput(input.bytes, input.boundary, cap);
            string root = Directory.CreateTempSubdirectory("ryu-header-").FullName;
            try
            {
                string entry = Payload.Extract(source, root, () => ++calls == stop);
                if (expected is not null || entry != Path.Combine(root, file)
                    || !File.ReadAllBytes(entry).AsSpan().SequenceEqual(data)
                    || (!OperatingSystem.IsWindows() && (int)File.GetUnixFileMode(entry) != 0x1ed))
                    throw new Exception("解包结果异常");
                proof.AppendLine("OK");
            }
            catch (Exception e) when (e.GetType() == expected)
            {
                proof.AppendLine(e.GetType().Name + ":" + e.Message);
            }
            finally { Directory.Delete(root, true); }
            checks++;
        }
        var full = Compress(valid);
        Test(full);
        foreach (int cap in new[] { 1, 2, 3, 7, 13 }) Test(full, cap: cap);
        foreach (int offset in new[] { directory, header })
        {
            for (int n = 0; n < 13; n++)
            {
                Test(Compress(valid[..(offset + n)]), typeof(EndOfStreamException), cap: 1);
                if (n == 0) continue;
                var packed = Compress(valid, offset + n);
                using var input = new SplitInput(packed.bytes, packed.boundary, int.MaxValue);
                using var decoded = new DecodedPayloadStream(input);
                decoded.ReadExactly(new byte[offset]);
                // 不能只限制压缩流；实证解码流一次只返回 n 个头字节。
                int read = decoded.Read(new byte[13]);
                if (read != n) throw new Exception($"预期短读 {n} 字节，实际 {read}");
                Test(packed);
            }
        }
        foreach (int point in new[] { 1, 2, 3 })
            Test(full, typeof(OperationCanceledException), stop: point);
        foreach (int offset in new[] { directory, header })
        {
            var bad = (byte[])valid.Clone();
            bad[offset] = 2;
            Test(Compress(bad), typeof(InvalidDataException));
            bad = (byte[])valid.Clone();
            BinaryPrimitives.WriteUInt32LittleEndian(bad.AsSpan(offset + 1), 0x200u);
            Test(Compress(bad), typeof(InvalidDataException));
            bad = (byte[])valid.Clone();
            BinaryPrimitives.WriteUInt64LittleEndian(bad.AsSpan(offset + 5), offset == directory ? 1UL : (1UL << 32) + 1);
            Test(Compress(bad), typeof(InvalidDataException));
        }
        Test(Compress([.. valid, 0]), typeof(InvalidDataException));
        Test(([.. full.bytes, 0], 0), typeof(InvalidDataException));
        Test((full.bytes[..^1], 0), typeof(EndOfStreamException));
        valid[^1] ^= 1;
        Test(Compress(valid), typeof(InvalidDataException));
        if (checks != 69) throw new Exception("缺少预期校验");
        Console.WriteLine($"parity {checks}: 解码短读 24 项，头截断 26 项");
        Console.Write(proof.ToString());
    }
}

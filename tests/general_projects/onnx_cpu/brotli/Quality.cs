// 仅同机实验用：使用正式解码器逐字验证，验证开销不计入打包或首响应。
internal static class Quality
{
    private static void Main(string[] args)
    {
        if (args is ["verify", string input, string packed])
        {
            try { Verify(input, packed); }
            catch (Exception e) when (e is EndOfStreamException or InvalidDataException)
            {
                Console.Error.WriteLine("REJECT");
                Environment.ExitCode = 7;
            }
            return;
        }
        if (args is not [string profile]) throw new ArgumentException();
        long t = System.Diagnostics.Stopwatch.GetTimestamp();
        using (var raw = File.OpenRead("payload.raw"))
        using (var destination = File.Create("payload.br"))
        using (var compressor = profile == "Optimal"
            ? new BrotliStream(destination, CompressionLevel.Optimal)
            : new BrotliStream(destination, new BrotliCompressionOptions { Quality = int.Parse(profile) }))
        {
            raw.CopyTo(compressor);
        }
        long ns = (System.Diagnostics.Stopwatch.GetTimestamp() - t);
        if (System.Diagnostics.Stopwatch.Frequency != 1_000_000_000) throw new InvalidOperationException();
        Verify("payload.raw", "payload.br");
        Console.WriteLine(ns);
    }

    private static void Verify(string input, string packed)
    {
        using var raw = File.OpenRead(input);
        using var data = File.OpenRead(packed);
        using var source = new DecodedPayloadStream(data);
        byte[] expected = new byte[128 * 1024], actual = new byte[expected.Length];
        int n;
        while ((n = raw.Read(expected)) != 0)
        {
            source.ReadExactly(actual.AsSpan(0, n));
            if (!actual.AsSpan(0, n).SequenceEqual(expected.AsSpan(0, n)))
                throw new InvalidDataException("原始归档不一致");
        }
        if (source.ReadByte() != -1) throw new InvalidDataException("解码超出原始归档");
    }
}

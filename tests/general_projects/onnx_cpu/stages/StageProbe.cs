
// 只追加到仓库外诊断副本；子进程看不到开关，报告不经过应用三流。
internal static class Probe
{
    internal static readonly bool Enabled = Environment.GetEnvironmentVariable("RYUPY_STAGE_TRACE") == "1";
    internal static long Enter, Ready, Opened, Extracted, Spawn, Started, Exited;
    internal static long Decode, Input, FileIo, Write, Permissions, DirectoryIo;
    internal static long Compressed, Raw, FileBytes, Calls, Files, Nodes;
    internal static long Now() => Enabled ? System.Diagnostics.Stopwatch.GetTimestamp() : 0;
    internal static void Finish()
    {
        if (!Enabled || Exited == 0) return;
        long end = Now();
        long[] data = {
            System.Diagnostics.Stopwatch.Frequency, Enter, Ready, Opened, Extracted,
            Spawn, Started, Exited, end, Decode, Input, FileIo, Write, Permissions,
            DirectoryIo, Compressed, Raw, FileBytes, Calls, Files, Nodes
        };
        using var file = new FileStream("stages.bin", FileMode.CreateNew, FileAccess.Write, FileShare.None);
        using var writer = new BinaryWriter(file);
        foreach (long n in data) writer.Write(n);
    }
}

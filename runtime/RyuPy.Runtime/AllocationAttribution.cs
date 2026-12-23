using System;
using System.IO;
using System.Threading;
namespace RyuPy.Runtime;
// 仅诊断：无强制 GC。prefix/suffix 包含其内部签名，两者不是互斥成本；不能相加。
internal static class AllocationAttribution
{
    internal static long PrefixBytes, SuffixBytes, NativeInputArrayBytes, NativeCreators, SignatureOutputs, Signatures, ZeroSignatures;
    internal static void Add(ref long value, long delta) => Interlocked.Add(ref value, delta);
    internal static void Write()
    {
        string? path = Environment.GetEnvironmentVariable("RYUPY_TEST_ALLOC_ATTRIBUTION");
        if (path is null) return;
        long a = GC.GetAllocatedBytesForCurrentThread(); long b = GC.GetAllocatedBytesForCurrentThread();
        File.WriteAllText(path, string.Join(",", new long[] { PrefixBytes, SuffixBytes, NativeInputArrayBytes, NativeCreators, SignatureOutputs, Signatures, ZeroSignatures, b-a }));
    }
}

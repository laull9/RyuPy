using System;
using System.IO;
using System.Threading;
namespace RyuPy.Runtime;
// 精确计数只围住原有托管分配。IgnoreCase 可包含首次 BuildCases，不把两者相加。
internal static class RegexAllocationEvidence
{
    internal static bool Started;
    private static long seen, bytes, eligible, sizeEligible, units, post, postEligible, ignores, ignoreBytes, ignorePost, graphs, graphBytes, graphPost;
    internal static void CountMap(long b, int length, bool identity)
    {
        Interlocked.Increment(ref seen); Interlocked.Add(ref bytes, b); Interlocked.Add(ref units,length);
        if (Started) Interlocked.Add(ref post,b);
        if (!identity) return;
        Interlocked.Increment(ref eligible); Interlocked.Add(ref sizeEligible,b);
        if (Started) Interlocked.Add(ref postEligible,b);
    }
    internal static void CountIgnore(long b) { Interlocked.Increment(ref ignores); Interlocked.Add(ref ignoreBytes,b); if (Started) Interlocked.Add(ref ignorePost,b); }
    internal static void CountGraph(long b) { Interlocked.Increment(ref graphs); Interlocked.Add(ref graphBytes,b); if (Started) Interlocked.Add(ref graphPost,b); }
    internal static void Write()
    {
        string? p = Environment.GetEnvironmentVariable("RYUPY_TEST_REGEX_ALLOC_PHASE"); if (p is null) return;
        long x=GC.GetAllocatedBytesForCurrentThread(); long y=GC.GetAllocatedBytesForCurrentThread();
        File.WriteAllText(p,string.Join(",",new long[]{seen,bytes,eligible,sizeEligible,units,post,postEligible,ignores,ignoreBytes,ignorePost,graphs,graphBytes,graphPost,y-x}));
    }
}

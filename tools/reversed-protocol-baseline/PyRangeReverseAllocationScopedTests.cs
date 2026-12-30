using System;
using System.IO;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyRangeReverseAllocationScopedTests
{
    private static long Measure(long n)
    {
        var source = new PyRange(0, n, 1);
        long before = GC.GetAllocatedBytesForCurrentThread();
        var cursor = (IPyIterator)PyOps.CallBuiltin("reversed", [source], [], [])!;
        bool first = cursor.MoveNext();
        object? a = cursor.Current();
        bool second = cursor.MoveNext();
        object? b = cursor.Current();
        long bytes = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.True(first && second);
        Assert.Equal(n-1, a);
        Assert.Equal(n-2, b);
        GC.KeepAlive(cursor);
        return bytes;
    }

    [Fact]
    public void ReverseConstructionAllocationIsConstantForBoundedLengths()
    {
        for (int i=0; i<8; i++) { Measure(32); Measure(16384); }
        var small = new long[7];
        var large = new long[7];
        for (int i=0; i<7; i++)
        {
            // Alternate order while sampling a current-thread counter (not wall time/RSS).
            if ((i & 1)==0) { small[i]=Measure(32); large[i]=Measure(16384); }
            else { large[i]=Measure(16384); small[i]=Measure(32); }
        }
        string receipt = $"RANGE_REVERSE_ALLOC_SAFE_CANDIDATE sizes=32,16384 samples=7 small_bytes={string.Join(",",small)} large_bytes={string.Join(",",large)} after_warmup=8";
        File.WriteAllText(Path.Combine(Environment.GetEnvironmentVariable("WORKROOT")!, "receipts", "allocation.txt"), receipt);
        Array.Sort(small); Array.Sort(large);
        Assert.True(Math.Abs(large[3]-small[3]) <= 64 && small[6] < 896 && large[6] < 896, receipt);
    }
}

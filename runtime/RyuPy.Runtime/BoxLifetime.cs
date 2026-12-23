using System;
using System.IO;
using System.Threading;
namespace RyuPy.Runtime;
// 只记录原有分配。保持新盒身份及缓存边界，不修改任何产品、业务或小整数范围。
internal static class BoxLifetime
{
    internal static bool Started;
    private static long cached;
    private static readonly long[] counts=new long[18*4];
    internal static void Reused(){if(Started)Interlocked.Increment(ref cached);}
    internal static object Original(int site,long value)
    {
        if(!Started)return value;
        long a=GC.GetAllocatedBytesForCurrentThread();object box=value;
        long b=GC.GetAllocatedBytesForCurrentThread()-a;int index=site*4+(PyInt.IsSmall(value)?0:2);
        Interlocked.Increment(ref counts[index]);Interlocked.Add(ref counts[index+1],b);
        return box;
    }
    internal static void Write()
    {
        string? path=Environment.GetEnvironmentVariable("RYUPY_TEST_BOX_PROVENANCE");if(path is null)return;
        long a=GC.GetAllocatedBytesForCurrentThread();long b=GC.GetAllocatedBytesForCurrentThread();
        File.WriteAllText(path,cached.ToString(System.Globalization.CultureInfo.InvariantCulture)+","+string.Join(",",counts)+","+(b-a));
    }
}

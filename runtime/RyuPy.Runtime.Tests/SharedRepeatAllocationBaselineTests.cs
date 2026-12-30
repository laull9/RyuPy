// 直接测量现有重复内核的线程累计分配量；保留输出并在计数窗口外校验真实对象和码点。
using System;
using System.IO;
using System.Text;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public sealed class SharedRepeatAllocationBaselineTests
{
    [Fact]
    public void MeasureCurrentThreadWithRetainedActualRepeatOutputs()
    {
        const int warm = 128;
        const int calls = 128;
        string ascii = new string('x', 1);
        string record = new string("row,field".AsSpan());
        string astral = new string("a界😀".AsSpan());
        string lone = new string("\ud800x".AsSpan());
        string edge = new string("\ude00x\ud83d".AsSpan());
        string split = PyOps.UnicodeFromCodePoints("\0\ud83d\0\ude00");
        Assert.False(PyUnicodePoints.Has(ascii));
        Assert.False(PyUnicodePoints.Has(record));
        Assert.False(PyUnicodePoints.Has(astral));
        Assert.False(PyUnicodePoints.Has(lone));
        Assert.False(PyUnicodePoints.Has(edge));
        Assert.True(PyUnicodePoints.Has(split));
        Assert.True(char.IsLowSurrogate(edge[0]) && char.IsHighSurrogate(edge[^1]));
        var log = new StringBuilder();
        foreach (var (name, source) in new (string, string)[]
            { ("char", ascii), ("record", record), ("astral", astral), ("lone", lone), ("boundary", edge), ("split", split) })
        foreach (int count in new[] { 0, 1, 2, 8, 4096 })
        {
            string raw = string.Concat(System.Linq.Enumerable.Repeat(source, count));
            string points = PyUnicodePoints.Points(source);
            string expectedPoints = string.Concat(System.Linq.Enumerable.Repeat(points, count));
            bool sensitive = name is "boundary" or "split";
            for (int i = 0; i < warm; i++) GC.KeepAlive(PyUnicodePoints.Repeat(source, count));
            for (int round = 0; round < 3; round++)
            {
                var retained = new string[calls];
                long before = GC.GetAllocatedBytesForCurrentThread();
                for (int i = 0; i < calls; i++)
                    retained[i] = PyUnicodePoints.Repeat(source, count);
                long bytes = GC.GetAllocatedBytesForCurrentThread() - before;
                for (int i = 0; i < calls; i++)
                {
                    Assert.Equal(raw, retained[i]);
                    if (count == 0) Assert.Same(string.Empty, retained[i]);
                    else if (count == 1) Assert.Same(source, retained[i]);
                    else
                    {
                        Assert.NotSame(source, retained[i]);
                        if (i != 0) Assert.NotSame(retained[i-1], retained[i]);
                    }
                    Assert.Equal(sensitive && count > 1 || name == "split" && count == 1, PyUnicodePoints.Has(retained[i]));
                }
                Assert.Equal(expectedPoints, PyUnicodePoints.Points(retained[0]));
                Assert.Equal(expectedPoints, PyUnicodePoints.Points(retained[^1]));
                string row = $"REPEAT_ALLOC {name}-{count} warm={warm} calls={calls} round={round} bytes={bytes} length={raw.Length} points={expectedPoints.Length/2}";
                log.AppendLine(row);
                GC.KeepAlive(retained);
            }
        }
        File.WriteAllText(Path.Combine(Environment.GetEnvironmentVariable("RUNNER_TEMP")!, "repeat-allocation.txt"), log.ToString());
    }
}

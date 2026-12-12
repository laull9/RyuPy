// read1 的真实一次 Stream.Read、短读、EOF、错误上下文；不依赖文件系统块大小。
using System.IO;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyIOReadOneTests
{
    private sealed class Probe(byte[] data) : MemoryStream(data)
    {
        public readonly List<int> Requests = new();
        public bool Fail;
        public override int Read(byte[] buffer, int offset, int count)
        {
            Requests.Add(count);
            if (Fail) throw new IOException("would block");
            return base.Read(buffer, offset, Math.Min(count, 2));
        }
    }

    private static object? Call(PyIOBinary stream, params object?[] args) =>
        PyOps.CallValue(stream.GetAttr("read1"), args, [], []);
    private static byte[] Read(PyIOBinary stream, params object?[] args) =>
        Assert.IsType<PyBytes>(Call(stream, args)).Bytes;

    [Fact]
    public void ShortReadDoesNotLoopAndZeroDoesNotTouchStream()
    {
        using var raw = new Probe([1, 2, 3, 4, 5]);
        var stream = new PyIOBinary(raw);
        Assert.Empty(Read(stream, 0L));
        Assert.Empty(raw.Requests);
        Assert.Equal(new byte[] { 1, 2 }, Read(stream, 17L));
        Assert.Equal(2, raw.Position);
        Assert.Equal(new byte[] { 3, 4 }, Read(stream, -2L));
        Assert.Equal(new byte[] { 5 }, Read(stream));
        Assert.Empty(Read(stream, 5L));
        Assert.Equal(new int[] { 5, 3, 1 }, raw.Requests);
    }

    [Fact]
    public void BytesIoBoundsHugeLegalRequestsByRemainingBytes()
    {
        using var raw = new Probe([1, 2, 3]);
        var stream = new PyIOBinary(raw);
        Assert.Equal(new byte[] { 1, 2 }, Read(stream, long.MaxValue));
        Assert.Equal(new byte[] { 3 }, Read(stream, PyNone.Instance));
        raw.Position = 12;
        Assert.Empty(Read(stream));
        Assert.Equal(12, raw.Position);
        Assert.Equal(new int[] { 3, 1 }, raw.Requests);
    }

    [Fact]
    public void DoesNotExposeReadOneOnOtherLayouts()
    {
        using var raw = new Probe([1]);
        Assert.Throws<PyAttributeError>(() => new PyIOBinary(raw, name: "binary").GetAttr("read1"));
        Assert.Throws<PyAttributeError>(() => new PyIOBinary(raw, name: "raw", raw: true).GetAttr("read1"));
        Assert.Throws<PyAttributeError>(() => new PyIOBinary(raw, readable: false).GetAttr("read1"));
        Assert.Throws<PyAttributeError>(() => new PyIOBinary(Stream.Null).GetAttr("read1"));
        Assert.Empty(raw.Requests);
    }

    [Fact]
    public void HostFailureIsNotRetriedOrSwallowedAndKeepsActiveException()
    {
        using var raw = new Probe([7]) { Fail = true };
        var stream = new PyIOBinary(raw);
        var outer = new PyValueError("outer");
        object? previous = PyErrors.EnterHandler(outer);
        long depth = PyTraceback.PushFrame("owner.py", "load");
        try
        {
            PyTraceback.SetLine(37);
            var error = Assert.Throws<PyOSError>(() => Call(stream, 5L));
            Assert.Same(outer, error.Context);
            Assert.Same(outer, PyErrors.Current);
            Assert.Equal(new PyStackFrame("owner.py", "load", 37), error.Frames[0]);
            Assert.Equal(new int[] { 1 }, raw.Requests);
            Assert.Equal(0, raw.Position);
            raw.Fail = false;
            Assert.Equal(new byte[] { 7 }, Read(stream, 1L));
        }
        finally { PyTraceback.PopTo(depth); PyErrors.LeaveHandler(previous); }
    }
}

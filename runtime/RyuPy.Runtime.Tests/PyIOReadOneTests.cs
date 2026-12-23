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
        public bool InvalidCount;
        public override int Read(byte[] buffer, int offset, int count)
        {
            Requests.Add(count);
            if (Fail) throw new IOException("would block");
            if (InvalidCount) return count + 1;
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

#if !TRACE_ADAPTER_TEST
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void ArgumentAndAdapterFailuresGetOwnTraceWithoutReadingOnArgumentErrors(bool traceV1)
    {
        Assert.Null(PyTraceProduct.Active);
        PyTraceback.Reset();
        PyAtexit.Clear();
        PySystem.Initialize("read-one-error.py", []);
        if (traceV1) PyTraceProduct.Enter(1);
        long depth = PyTraceback.PushFrame("read-one-error.py", "probe");
        PyTraceback.SetLine(12);
        var outer = new PyValueError("outer");
        var previous = PyErrors.EnterHandler(outer);
        try
        {
            using var raw = new Probe([2]) { InvalidCount = true };
            var stream = new PyIOBinary(raw);
            Check(Assert.Throws<PyTypeError>(() => Call(stream, "not an index")),
                "argument should be integer or None, not 'str'");
            Check(Assert.Throws<PyOverflowError>(() => Call(stream, System.Numerics.BigInteger.One << 63)),
                "cannot fit 'int' into an index-sized integer");
            Assert.Empty(raw.Requests);
            Check(Assert.Throws<PyOSError>(() => Call(stream, 1L)), "invalid count from underlying binary read");
            Assert.Equal(new[] { 1 }, raw.Requests);
            Assert.Equal(0, raw.Position);
            PyOps.CallValue(stream.GetAttr("close"), [], [], []);
            Check(Assert.Throws<PyValueError>(() => Call(stream, 0L)), "I/O operation on closed file.");
            Assert.Equal(new[] { 1 }, raw.Requests);
            Assert.Null(outer.TraceProductBinding);
            Assert.Same(outer, PyErrors.Current);
        }
        finally
        {
            PyErrors.LeaveHandler(previous);
            PyTraceback.PopTo(depth);
            if (traceV1) PyTraceProduct.Exit();
        }

        void Check(PyBaseException error, string message)
        {
            Assert.Equal(message, error.Message);
            if (traceV1)
            {
                Assert.Same(PyTraceProduct.Active, error.TraceProductBinding?.Scope);
                PyTraceProduct.Handle(error, depth);
            }
            else Assert.Null(error.TraceProductBinding);
            Assert.Equal(new PyStackFrame("read-one-error.py", "probe", 12), Assert.Single(error.Frames));
            Assert.Same(outer, error.Context);
        }
    }
#endif
}

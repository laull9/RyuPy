// 构造器只接受真实本地内存布局；不同接收者、外部关闭和失败后恢复不能混用状态。
#if NATIVE_UTF8_BUFFER
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PyUtf8BufferTests
{
    private static object Wrap(object b) => PyTextStreamIdentity.Type.Invoke([b, "utf-8"], [], [])!;
    private static object? Call(object w, string method, params object?[] args) => PyOps.CallMethod(w, method, args, [], []);

    private sealed class Impostor : PyNativeObject
    {
        public override string TypeName => "BytesIO";
        public override object? GetAttr(string key) => throw new InvalidOperationException("不得调用接口探测");
    }

    [Fact]
    public void OnlyTrueNativeStorageCanBeBorrowed()
    {
        Assert.Throws<PyNotImplementedError>(() => Wrap(new Impostor()));
        Assert.Throws<PyNotImplementedError>(() => Wrap(PyIO.CreateStringIO([], [], [])!));
        Assert.Throws<PyNotImplementedError>(() => Wrap(new PyIOBinary(new MemoryStream(), writable: false)));
#if NATIVE_UTF8_BUFFER_SUBCLASS
        Assert.Same(PyTextStreamIdentity.Type, PyRuntimeBases.Validate(PyTextStreamIdentity.Type));
#else
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(PyTextStreamIdentity.Type));
#endif
    }

    [Fact]
    public void SharedBufferHasIndependentWrapperPendingWritesAndCloseState()
    {
        var b = PyIO.CreateBytesIO([], [], [])!;
        var a = Wrap(b); var c = Wrap(b);
        Assert.Same(b, PyObject.GetAttr(a, "buffer"));
        Assert.Same(PyTextStreamIdentity.Type, PyObject.TypeOf(a));
        Call(a, "write", "前"); Call(c, "write", "乙");
        Assert.Empty(((PyBytes)Call(b, "getvalue")!).Bytes);
        Assert.Same(b, Call(c, "detach"));
        Call(a, "flush");
        Assert.Equal("乙前", System.Text.Encoding.UTF8.GetString(((PyBytes)Call(b, "getvalue")!).Bytes));
        Assert.Throws<PyValueError>(() => Call(c, "flush"));
        Call(b, "close"); Assert.Equal(true, PyObject.GetAttr(a, "closed"));
        Assert.Throws<PyValueError>(() => Call(a, "detach"));
        Assert.Same(b, PyObject.GetAttr(a, "buffer"));
    }

    [Fact]
    public void UndecodableBytesAdvanceUnderlyingCursorWithoutClosingOrForgingSuccess()
    {
        var b = PyIO.CreateBytesIO([new PyBytes([0xe2, 0x82])], [], [])!;
        var w = Wrap(b);
        var err = Assert.ThrowsAny<PyUnicodeDecodeError>(() => Call(w, "read"));
        Assert.Equal("'utf-8' codec can't decode bytes in position 0-1: unexpected end of data", err.PyMessage);
        Assert.Equal(2L, Call(b, "tell")); Assert.Equal("", Call(w, "read"));
        Call(b, "seek", 0L); Call(b, "write", new PyBytes([0x6f, 0x6b]));
        Call(w, "seek", 0L); Assert.Equal("ok", Call(w, "read")); Assert.Same(b, Call(w, "detach"));
    }
}
#endif

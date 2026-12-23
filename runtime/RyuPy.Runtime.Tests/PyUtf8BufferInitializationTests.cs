// 验证显式 base 初始化的接收者和状态提交点。初始化失败不自行关闭调用方持有的流。
#if NATIVE_UTF8_BUFFER_INIT
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public sealed class PyUtf8BufferInitializationTests
{
    private static object Empty() => PyIO.CreateBytesIO([], [], [])!;
    private static object? Call(object obj, string method, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(obj, method), args, [], []);
    private static PyClass Class(string name)
    {
        var cls = (PyClass)PyOps.PrepareRuntimeDerivedClass(name, [PyTextStreamIdentity.Type]);
        cls.FinalizeOrdinaryConstruction();
        return cls;
    }
    [Fact]
    public void IdenticalUninitializedAllocationAndBoundDescriptorHaveNoImplicitBuffer()
    {
        var type = Class("Receipt");
        var root = PyTextStreamIdentity.Type;
        object? allocator = PyObject.GetAttr(root, "__new__");
        Assert.Same(allocator, PyObject.GetAttr(type, "__new__"));
        Assert.Same(allocator, PyBaseObjectMethods.Unbound("__new__"));
        var obj = PyOps.CallValue(allocator, [type, 123], ["other"], [321])!;
        Assert.Same(type, PyObject.TypeOf(obj));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(obj, "buffer"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(obj, "encoding"));
        var init = PyObject.GetAttr(obj, "__init__");
        Assert.Same(obj, PyObject.GetAttr(init, "__self__"));
        Assert.Throws<PyValueError>(() => Call(obj, "flush"));
        var a = Empty();
        PyOps.CallValue(init, [a], ["encoding"], ["utf-8"]);
        Assert.Same(a, Call(obj, "detach"));
        Assert.Throws<PyNotImplementedError>(() => PyOps.MakeClass("Stale", [root], null));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root));
    }
    [Fact]
    public void FailedReinitializeDistinguishesBindingFromCommitAndOldOwnerRemainsOpen()
    {
        var cls = Class("Log"); var a = Empty(); var b = Empty();
        var obj = cls.Invoke([a, "utf-8"], [], [])!;
        Call(obj, "write", "pending");
        var rootInit = PyObject.GetAttr(PyTextStreamIdentity.Type, "__init__");
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(rootInit, [obj,b], ["typo"], [1]));
        Assert.Equal(false, PyObject.GetAttr(obj, "closed"));
        Assert.Throws<PyValueError>(() => PyOps.CallValue(rootInit, [obj,b,"utf-8"], ["newline"], ["!"]));
        Assert.Same(a, PyObject.GetAttr(obj, "buffer"));
        Assert.Throws<PyValueError>(() => Call(obj, "close"));
        Call(b, "close");
        Assert.Throws<PyValueError>(() => PyOps.CallValue(rootInit, [obj,b,"UTF8"], [], []));
        Assert.Same(b, PyObject.GetAttr(obj, "buffer")); Assert.Equal("UTF8", PyObject.GetAttr(obj, "encoding"));
        Assert.Throws<PyValueError>(() => PyObject.GetAttr(obj, "errors"));
        Assert.Equal(false, PyObject.GetAttr(a, "closed")); Assert.Empty(((PyBytes)Call(a, "getvalue")!).Bytes);
        PyOps.CallValue(rootInit, [obj,a,"utf-8"], [], []);
        Assert.Same(a, Call(obj, "detach"));
    }
}
#endif

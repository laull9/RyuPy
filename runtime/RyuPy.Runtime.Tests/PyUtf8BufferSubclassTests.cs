// 检查子类确实使用同一个原生 receiver；两类不共享状态，也不能事后改绑关键协议。
#if NATIVE_UTF8_BUFFER_SUBCLASS
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public sealed class PyUtf8BufferSubclassTests
{
    private static PyClass Candidate(string name)
    {
        Assert.Same(PyTextStreamIdentity.Type, PyRuntimeBases.ValidateUtf8Declaration(PyTextStreamIdentity.Type));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(PyTextStreamIdentity.Type));
        Assert.Throws<PyNotImplementedError>(() => PyOps.MakeClass(name, [PyTextStreamIdentity.Type], null));
        var cls = (PyClass)PyOps.PrepareRuntimeDerivedClass(name, [PyTextStreamIdentity.Type]);
        cls.FinalizeOrdinaryConstruction();
        return cls;
    }
    [Fact]
    public void RealReceiverRetainsIdentityAcrossDetachAndRejectsWrongRoot()
    {
        var a = Candidate("Alpha"); var b = Candidate("Beta");
        var stream = PyIO.CreateBytesIO([], [], [])!;
        var wrapper = a.Invoke([stream, "utf-8"], [], [])!;
        Assert.Same(a, PyObject.TypeOf(wrapper)); Assert.True(PyObject.IsInstance(wrapper, a));
        Assert.False(PyObject.IsInstance(wrapper, b));
        var method = PyObject.GetAttr(wrapper, "detach");
        Assert.Same(wrapper, PyObject.GetAttr(method, "__self__"));
        Assert.Same(stream, PyOps.CallValue(method, [], [], []));
        Assert.Same(a, PyObject.TypeOf(wrapper));
        var exact = PyTextStreamIdentity.Type.Invoke([PyIO.CreateBytesIO([], [], []), "utf-8"], [], []);
        Assert.False(PyObject.IsInstance(exact, a));
    }

    [Theory]
    [InlineData("dict")]
    [InlineData("Counter")]
    public void NativeContainerNamesCannotClaimStreamStorage(string name)
    {
        PyNativeModules.Register();
        var cls = Candidate(name);
        var obj = cls.Invoke([PyIO.CreateBytesIO([], [], []), "utf-8"], [], [])!;
        Assert.Same(cls, PyObject.TypeOf(obj));
        Assert.Equal(false, PyOps.CallBuiltin("isinstance", [obj, PyType.Get("dict")], [], []));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [cls, PyType.Get("dict")], [], []));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [obj, PyType.Get("object")], [], []));
    }

    [Fact]
    public void IncompatibleClassMustNotAcquireNativeBufferOwnership()
    {
        var cls = Candidate("TextIOWrapper");
        var raw = PyIO.CreateBytesIO([], [], [])!;
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(cls, "__del__", PyNone.Instance));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(cls, "flush", "trap"));
        Assert.Throws<PyNotImplementedError>(() => cls.Invoke([PyIO.CreateStringIO([], [], []), "utf-8"], [], []));
        var ok = cls.Invoke([raw, "utf-8"], [], [])!;
        Assert.Same(raw, PyObject.GetAttr(ok, "buffer"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(ok, "flush", "trap"));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(cls));
    }
}
#endif

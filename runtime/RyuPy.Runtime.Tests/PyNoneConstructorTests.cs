namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyNoneConstructorTests
{
    private static object Root => PyObject.TypeOf(PyNone.Instance);
    private static object? Call(object? obj, object?[] args, object?[] names, object?[] values)
        => PyOps.CallValue(obj, args, names, values);

    [Fact]
    public void SavedReductionTargetCreatesOnlyTheSingleton()
    {
        var target = Root;
        Assert.Same(target, PyObject.GetAttr(PyNone.Instance, "__class__"));
        Assert.Equal("builtins", PyObject.GetAttr(target, "__module__"));
        Assert.Equal(true, PyOps.CallBuiltin("callable", [target], [], []));
        Assert.Same(PyNone.Instance, Call(target, [], [], []));
        Assert.Same(PyNone.Instance, Call(target, [], [PyNone.Instance], [new PyDict()]));
        Assert.Same(target, PyObject.TypeOf(Call(target, [], [], [])));
        Assert.Throws<PyTypeError>(() => Call(PyNone.Instance, [], [], []));
    }

    [Fact]
    public void SameSpellingDoesNotConferSingletonIdentity()
    {
        var cls = (PyClass)PyOps.MakeClass("NoneType", [], null);
        PyOps.FinalizeOrdinaryClass(cls);
        var x = Call(cls, [], [], []);
        Assert.Same(cls, PyObject.TypeOf(x));
        Assert.Equal(false, PyOps.CallBuiltin("isinstance", [x, Root], [], []));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [cls, Root], [], []));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [x, cls], [], []));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [PyNone.Instance, Root], [], []));
    }

    [Fact]
    public void ArityErrorsKeepTheCurrentException()
    {
        var cause = new PyValueError("before");
        var previous = PyErrors.EnterHandler(cause);
        try
        {
            void Reject(object?[] args, object?[] names, object?[] values)
            {
                var error = Assert.Throws<PyTypeError>(() => Call(Root, args, names, values));
                Assert.Equal("NoneType takes no arguments", error.PyMessage);
                Assert.Same(cause, error.Context);
            }
            Reject([1L], [], []);
            Reject([], ["key"], [2L]);
            Reject([3L], ["key"], [4L]);
        }
        finally { PyErrors.LeaveHandler(previous); }
    }
}

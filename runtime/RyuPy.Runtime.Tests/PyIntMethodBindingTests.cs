// 原生整数类的真实绑定方法复用普通 MethodType 对象；仅在既有显式整数构建编入。
#if NATIVE_INT_SUBCLASS
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyIntMethodBindingTests
{
    private static object? Call(object callable, params object?[] args) =>
        PyOps.CallValue(callable, args, [], []);

    [Fact]
    public void SameValueDifferentReceiversNeverShareMethodKeys()
    {
        var root = PyType.Get("int");
        var cls = PyIntSubclass.Begin("Counter", [root]);
        object? seen = null;
        var f = PyNativeFunctions.Create("show", ["self"], [null], 1, args =>
        {
            seen = args[0]; return 19L;
        });
        cls.SetAttr("show", f);
        PyOps.FinalizeOrdinaryClass(cls);
        PyModuleInstances.ClassCellGuard(cls);
        var a = Call(cls, 7L)!;
        var b = Call(cls, 7L)!;
        var first = Assert.IsType<PyExplicitMethod>(PyObject.GetAttr(a, "show"));
        var second = Assert.IsType<PyExplicitMethod>(PyObject.GetAttr(a, "show"));
        var other = Assert.IsType<PyExplicitMethod>(PyObject.GetAttr(b, "show"));
        Assert.Same(f, first.GetAttr("__func__"));
        Assert.Same(a, first.GetAttr("__self__"));
        Assert.Same(PyType.Get("method"), PyObject.TypeOf(first));
        Assert.NotSame(first, second);
        Assert.True(PyHash.Equal(first, second));
        Assert.False(PyHash.Equal(first, other));
        Assert.Equal(PyHash.Of(first), PyHash.Of(second));
        Assert.True(PyHash.Equal(a, b));
        Assert.Equal(19L, Call(first));
        Assert.Same(a, seen);
        Assert.Throws<PyAttributeError>(() => first.SetAttr("__self__", b));
        PyObject.SetAttr(a, "show", f);
        Assert.Same(f, PyObject.GetAttr(a, "show"));
        PyObject.DelAttr(a, "show");
        Assert.True(PyHash.Equal(first, PyObject.GetAttr(a, "show")));
        Assert.Equal(19L, Call(other));
        Assert.Same(b, seen);
    }
}
#endif

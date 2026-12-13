// 冷定义与类体 ABI：所有测试仅在独立诊断构建启用。
#if STRICT_INT_PROBE
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyStrictIntAbiTests
{
    private static object Begin() => PyOps.PrepareStrictIntClass("Counter", [PyType.Get("int")]);
    private static object Call(object method, params object?[] args) => PyOps.CallValue(method, args, [], [])!;
    private static PyFunction Reducer(object? factory, PyTuple args, bool usesSuper = false) =>
        new("__reduce__", PySignature.Create("__reduce__", ["item", "factory", "args"],
            ["pos", "pos", "pos"], ["0", "1", "1"]),
            (fn, pos, names, values) =>
            {
                var bound = PyBinder.Bind(fn.Signature, pos, names, values, fn.Defaults);
                return new PyTuple([bound[1], bound[2]]);
            }, [null, factory, args], usesSuper);

    [Fact]
    public void RealBodyPreservesDefinitionTimeDefaultsAndOverrides()
    {
        var cls = Begin();
        var none = PyObject.TypeOf(PyNone.Instance);
        var empty = new PyTuple([]);
        var fn = Reducer(none, empty);
        Assert.False(PyOps.ClassNamespaceContains(cls, "type"));
        PyOps.SetAttr(cls, "__doc__", "payload");
        PyOps.SetAttr(cls, "__reduce__", fn);
        Assert.True(PyOps.ClassNamespaceContains(cls, "__reduce__"));
        PyOps.FinalizeOrdinaryClass(cls);
        PyModuleInstances.ClassCellGuard(cls);
        var x = Call(cls, -1L);
        Assert.Same(cls, PyObject.TypeOf(x));
        Assert.Same(fn, PyObject.GetAttr(cls, "__reduce__"));
        Assert.Equal("payload", PyObject.GetAttr(cls, "__doc__"));
        var method = PyObject.GetAttr(x, "__reduce__")!;
        var row = Assert.IsType<PyTuple>(Call(method));
        Assert.Same(none, row.Items[0]);
        Assert.Same(empty, row.Items[1]);
        Assert.Same(PyNone.Instance, Call(row.Items[0]!));
        var overrideArgs = new PyTuple([8L]);
        var overridden = Assert.IsType<PyTuple>(PyOps.CallValue(method, [], ["args"], [overrideArgs]));
        Assert.Same(overrideArgs, overridden.Items[1]);
        Assert.Same(empty, Assert.IsType<PyTuple>(Call(fn, x)).Items[1]);
        Assert.Throws<PyNotImplementedError>(() => PyOps.SetAttr(cls, "__reduce__", fn));
        Assert.Same(cls, PyObject.TypeOf(Call(cls)));
    }

    [Fact]
    public void RejectOtherRootsMethodsAndPrematurePublication()
    {
        var root = PyType.Get("int");
        var none = PyType.Get("NoneType");
        foreach (object?[] bases in new object?[][] { [], [root, root], [PyType.Get("bool")], [new PyClass("int")], [1L] })
            Assert.Throws<PyNotImplementedError>(() => PyOps.PrepareStrictIntClass("Counter", bases));
        foreach (var invalid in new object[] { Reducer(root, new([])), Reducer(none, new([1L])),
            Reducer(none, new([]), true), new PyClass("__reduce__") })
        {
            var cls = Begin();
            Assert.Throws<PyNotImplementedError>(() => PyOps.SetAttr(cls, "__reduce__", invalid));
            Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(cls));
        }
        foreach (var key in new[] { "__new__", "__slots__", "__int__", "__index__", "__hash__", "__init__" })
            Assert.Throws<PyNotImplementedError>(() => PyOps.SetAttr(Begin(), key, none));
        var pending = Begin();
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ClassCellGuard(pending));
        Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(pending));
        var finished = Begin();
        PyOps.FinalizeOrdinaryClass(finished);
        Assert.Throws<PyNotImplementedError>(() => Call(finished));
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ClassCellGuard(finished));
        var repeated = Begin();
        PyOps.FinalizeOrdinaryClass(repeated);
        Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(repeated));
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ClassCellGuard(repeated));
    }
}
#endif

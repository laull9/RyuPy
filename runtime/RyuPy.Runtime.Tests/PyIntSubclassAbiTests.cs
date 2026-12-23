// 冷定义与类体 ABI：所有测试仅在独立诊断构建启用。
#if NATIVE_INT_SUBCLASS
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyIntSubclassAbiTests
{
    private static object Begin() => PyOps.PrepareIntSubclass("Counter", [PyType.Get("int")]);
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
    public void ExplicitRootAllocationSkipsOverrideAndStaticReadDoesNotBindSelf()
    {
        object cls = Begin();
        object rootNew = PyObject.GetAttr(PyType.Get("int"), "__new__")!;
        int calls = 0;
        var allocate = new PyFunction("__new__", PySignature.Create("__new__", ["cls", "v"],
            ["pos", "pos"], ["0", "0"]), (fn, args, names, values) =>
            {
                calls++;
                var supplied = PyBinder.Bind(fn.Signature, args, names, values, fn.Defaults);
                Assert.Same(cls, supplied[0]);
                return supplied[1] is string ? supplied[1] : Call(rootNew, cls, supplied[1]);
            }, [], false);
        PyOps.SetAttr(cls, "__new__", allocate);
        PyOps.FinalizeOrdinaryClass(cls);
        PyModuleInstances.ClassCellGuard(cls);
        var a = PyOps.CallValue(cls, [], ["v"], [3L])!;
        Assert.Same(cls, PyObject.TypeOf(a));
        Assert.Equal(3L, PyOps.ToIntValue(a));
        Assert.Same(allocate, PyObject.GetAttr(a, "__new__"));
        var b = Call(rootNew, cls, 2L);
        Assert.Equal(2L, PyOps.ToIntValue(b));
        var marker = "not an integer";
        Assert.Same(marker, Call(cls, marker));
        Assert.Equal(2, calls);
        PyObject.SetAttr(a, "__new__", marker);
        Assert.Same(marker, PyObject.GetAttr(a, "__new__"));
        Assert.Same(cls, PyObject.TypeOf(Call(cls, 1L)));
        Assert.Equal(3, calls);
    }

    [Fact]
    public void StaticDescriptorsRouteThroughRealCapturedPicAndArrayCalls()
    {
        var cls = Begin();
        PyOps.FinalizeOrdinaryClass(cls);
        PyModuleInstances.ClassCellGuard(cls);
        var x = Call(cls, -1L);
        var root = PyType.Get("int");
        // 捕获判据针对接收者，不应为了四个静态槽位改变普通类型的全部方法。
        var captured = PyOps.IsModule(root);
        Assert.False(captured);
        foreach (var name in new[] { "__index__", "__int__", "__hash__", "__new__" })
        {
            var target = PyOps.CaptureModuleTarget(root, name);
            Assert.Same(root, target);
            var arg = name == "__new__" ? cls : x;
            var attr = PyObject.GetAttr(root, name)!;
            Assert.Same(attr, PyOps.PrepareMethod(root, name));
            object?[] results = [
                Call(attr, arg),
                PyPic.CallCapturedMethod1(1, captured, target, name, arg),
                PyOps.CallCapturedMethod(captured, target, name, [arg], [], []),
            ];
            foreach (var result in results)
            {
                if (name == "__new__")
                {
                    Assert.Same(cls, PyObject.TypeOf(result));
                    Assert.Equal(0L, PyOps.ToIntValue(result!));
                }
                else Assert.Equal(name == "__hash__" ? -2L : -1L, result);
            }
        }
        var fake = new PyClass("int");
        int count = 0;
        fake.SetAttr("__index__", new PyFunction("__index__", PySignature.Create("__index__", ["self"], ["pos"], ["0"]),
            (_, _, _, _) => { count++; return 7L; }, [], false));
        Assert.Throws<PyTypeError>(() => PyPic.CallMethod1(1, root, "__index__", new PyInstance(fake)));
        Assert.Equal(0, count);
        Assert.Throws<PyTypeError>(() => PyOps.CallMethod(root, "__new__", [PyType.Get("bool")], [], []));
        Assert.Throws<PyAttributeError>(() => PyOps.CallMethod(root, "__bogus__", [x], [], []));
        Assert.Equal(1L, PyPic.CallMethod1(1, root, "__index__", true));
        Assert.Equal(7L, PyPic.CallMethod1(1, fake, "__index__", new PyInstance(fake)));
        Assert.Equal(1, count);
    }

    [Fact]
    public void RejectOtherRootsMethodsAndPrematurePublication()
    {
        var root = PyType.Get("int");
        var none = PyType.Get("NoneType");
        foreach (object?[] bases in new object?[][] { [], [root, root], [PyType.Get("bool")], [new PyClass("int")], [1L] })
            Assert.Throws<PyNotImplementedError>(() => PyOps.PrepareIntSubclass("Counter", bases));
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

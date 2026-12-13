// 测试驻留模块根、构造字典和实际导入执行相互隔离。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyModuleConstructorTests
{
    private static readonly PyType Root = PyType.Get("module");

    [Fact]
    public void ConstructDoesNotReadRegisterOrExecuteAnyMatchingSource()
    {
        string name = "module_ctor_" + Guid.NewGuid().ToString("N");
        int touched = 0;
        PyModules.Register(name, "", "", () => touched++, _ => { touched++; throw new PyAttributeError("missing"); },
            (_, _, _) => touched++);
        Assert.False(PyModules.TryCached(name, out _));
        int prior = touched;
        var doc = new PyDict();
        var module = Assert.IsType<PyModule>(PyOps.CallValue(Root, [], ["doc", "name"], [doc, name]));
        Assert.Same(doc, module.GetAttr("__doc__"));
        var dict = Assert.IsType<PyDict>(module.GetAttr("__dict__"));
        Assert.False(dict.TryGet("__annotations__", out _));
        var annotations = Assert.IsType<PyDict>(module.GetAttr("__annotations__"));
        Assert.True(dict.TryGet("__annotations__", out var saved));
        Assert.Same(annotations, saved);
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.Execute(module));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [doc], [], []));
        Assert.Throws<PyAttributeError>(() => module.GetAttr("__builtins__"));
        Assert.Equal(prior, touched);
        Assert.False(PyModules.TryCached(name, out _));
        var original = PyModules.Import(name);
        Assert.NotSame(original, module);
        Assert.NotSame(original, PyOps.CallValue(Root, [name], [], []));
        Assert.Same(original, PyModules.Import(name));
    }

    [Fact]
    public void UnsupportedEntryPointsDoNotReinitializeProvidersOrInvokeCustomHooks()
    {
#if NATIVE_MODULE_SUBCLASS
        // 只允许直接根身份。未终结的模块子类不能实例化，也不能再作基类。
        Assert.Same(Root, PyRuntimeBases.Validate(Root));
        var candidate = Assert.IsType<PyClass>(PyOps.MakeClass("Direct", [Root], null));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(candidate, ["pending"], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(candidate));
#else
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(Root));
#endif
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(Root, "__new__"));
        int touched = 0;
        var provider = PyProvider.Module("provider", _ => { touched++; return "old"; }, (_, _, _) => touched++);
        var init = PyObject.GetAttr(Root, "__init__");
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(init, [provider, "new"], [], []));
        Assert.Equal(0, touched);
        var module = Assert.IsType<PyModule>(PyOps.CallValue(Root, ["actual"], [], []));
        module.SetAttr("__getattr__", init);
        Assert.Throws<PyNotImplementedError>(() => module.GetAttr("absent"));
        Assert.Equal("actual", module.GetAttr("__name__"));
    }
}

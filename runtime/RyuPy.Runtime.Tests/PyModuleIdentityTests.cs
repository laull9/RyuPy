// 真实模块、同名普通类与模块缓存别名；不以方法捕获标记作为类型证据。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyModuleIdentityTests
{
    private static readonly PyType Root = PyType.Get("module");

    [Fact]
    public void LiteralClassNameCannotForgeModuleAncestry()
    {
        var cls = Assert.IsType<PyClass>(PyOps.MakeClass("module", [], null));
        object? fake = cls.Invoke([], [], []);
        Assert.NotSame(Root, PyObject.TypeOf(fake));
        Assert.Equal(false, PyOps.CallBuiltin("isinstance", [fake, Root], [], []));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [cls, Root], [], []));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [fake, new PyTuple([Root, cls])], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallBuiltin("issubclass", [fake, Root], [], []));
    }

    [Fact]
    public void ProviderWithoutForeignPointerKeepsItsOwnAttributeProtocol()
    {
        object? actual = "original";
        var module = PyProvider.Module("provider", _ => actual, (_, _, replacement) => actual = replacement);
        Assert.Equal("original", module.GetAttr("__class__"));
        module.SetAttr("__class__", "new");
        Assert.Equal("new", actual);
    }

    [Fact]
    public void ClassDescriptorPrecedesSlotsAndNeverWritesOrPublishes()
    {
        string name = "module_identity_" + Guid.NewGuid().ToString("N");
        int probes = 0;
        PyModules.Register(name, "", "", () => { }, _ => { probes++; throw new PyAttributeError("missing"); },
            (_, _, _) => probes++);
        var module = PyModules.Import(name);
        int prior = probes;
        Assert.Same(Root, PyObject.TypeOf(module));
        Assert.Same(Root, PyModules.ImportAttr(name, "__class__"));
        Assert.Same(Root, module.GetAttr("__class__"));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [module, Root], [], []));
        Assert.Equal(true, PyOps.CallBuiltin("issubclass", [Root, Root], [], []));
        PyObject.SetAttr(module, "__class__", Root);
        Assert.Throws<PyTypeError>(() => PyModules.SetDynamic(module, "__class__", 2L));
        Assert.Throws<PyTypeError>(() => PyObject.DelAttr(module, "__class__"));
        Assert.Throws<PyTypeError>(() => module.SetAttr("__class__", PyBaseObject.Type));
        Assert.Equal(prior, probes);
        Assert.Same(module, PyModules.Import(name));
    }
}

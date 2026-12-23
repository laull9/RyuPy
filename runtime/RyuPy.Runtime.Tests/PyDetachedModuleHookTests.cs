// 未注册、独立构造的真实模块：仅以自身的字典和实际函数身份处理缺失属性。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyDetachedModuleHookTests
{
    private static PyModule Create(string name) =>
        Assert.IsType<PyModule>(PyOps.CallValue(PyType.Get("module"), [name], [], []));

    private static PyFunction Hook(Func<string, object?> body) => new("hook",
        PySignature.Create("hook", ["name"], ["pos"], ["0"]), (_, args, names, _) =>
        {
            Assert.Empty(names);
            return body(Assert.IsType<string>(Assert.Single(args)));
        }, []);

    [Fact]
    public void LiveRebindingAndReentryKeepReceiverIdentity()
    {
        var module = Create("same");
        var other = Create("same");
        var dict = Assert.IsType<PyDict>(module.GetAttr("__dict__"));
        var marker = new object();
        var events = new List<string>();
        var next = Hook(name => { events.Add(name); return marker; });
        var first = Hook(name =>
        {
            events.Add(name);
            dict.Set("__getattr__", next);
            return module.GetAttr("nested");
        });
        module.SetAttr("__getattr__", first);
        module.SetAttr("present", PyNone.Instance);
        Assert.Same(PyNone.Instance, module.GetAttr("present"));
        Assert.Same(first, module.GetAttr("__getattr__"));
        Assert.Same(dict, module.GetAttr("__dict__"));
        Assert.Same(PyType.Get("module"), module.GetAttr("__class__"));
        Assert.Same(module, PyObject.GetAttr(module.GetAttr("__init__"), "__self__"));
        Assert.Throws<PyNotImplementedError>(() => module.GetAttr("__str__"));
        Assert.Throws<PyAttributeError>(() => other.GetAttr("missing"));
        Assert.Empty(events);
        Assert.Same(marker, module.GetAttr("first"));
        Assert.Same(next, module.GetAttr("__getattr__"));
        Assert.Same(marker, module.GetAttr("first"));
        Assert.Equal(new[] { "first", "nested", "first" }, events);
        Assert.False(dict.TryGet("first", out _));
        module.SetAttr("__getattr__", PyNone.Instance);
        Assert.Throws<PyTypeError>(() => module.GetAttr("another"));
        Assert.Same(PyNone.Instance, module.GetAttr("__getattr__"));
    }

    [Fact]
    public void HookExceptionsEscapeUnchanged()
    {
        var module = Create("events");
        var missing = new PyAttributeError("different");
        var other = new PyValueError("other");
        module.SetAttr("__getattr__", Hook(_ => throw missing));
        Assert.Same(missing, Assert.Throws<PyAttributeError>(() => module.GetAttr("absent")));
        module.SetAttr("__getattr__", Hook(_ => throw other));
        Assert.Same(other, Assert.Throws<PyValueError>(() => module.GetAttr("absent")));
    }

    [Fact]
    public void RealAliasAndRegisteredModulesNeverOptInByName()
    {
        string name = "detached_" + Guid.NewGuid().ToString("N");
        var detached = Create(name);
        var count = 0;
        var hook = Hook(_ => ++count);
        detached.SetAttr("__getattr__", hook);
        PyModules.Register(name, "", "", () => { }, _ => throw new PyAttributeError("absent"), PyModules.SetDynamic);
        var real = PyModules.Import(name);
        real.SetAttr("__getattr__", hook);
        Assert.Throws<PyAttributeError>(() => real.GetAttr("absent"));
        Assert.Throws<PyImportError>(() => PyModules.ImportAttr(name, "absent"));
        Assert.Equal(1, detached.GetAttr("absent"));
        var alias = name + "_alias";
        PyOps.SetItem(new PyModuleView(), alias, detached);
        detached.SetAttr("__name__", "elsewhere");
        Assert.Same(detached, PyModules.Import(alias));
        Assert.Same(hook, PyModules.ImportAttr(alias, "__getattr__"));
        Assert.Throws<PyNotImplementedError>(() => PyModules.ImportAttr(alias, "absent"));
        Assert.Throws<PyNotImplementedError>(() => detached.GetAttr("absent"));
        Assert.Equal(1, count);
    }
}

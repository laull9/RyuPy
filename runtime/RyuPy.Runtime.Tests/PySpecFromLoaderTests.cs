// 通过公开 importlib.util 和普通属性协议核对有限 spec_from_loader 及其与已注册导入的隔离。
using RyuPy.Runtime;
using Xunit;
using Fixture = RyuPy.Runtime.Tests.SourceImportFixture;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PySpecFromLoaderTests
{
    private static object Function()
    {
        PyNativeModules.Register();
        return PyModules.ImportAttr("importlib.util", "spec_from_loader")!;
    }

    private static object Make(object name, object loader, string[]? keys = null, object?[]? values = null) =>
        PyOps.CallValue(Function(), [name, loader], keys ?? [], values ?? [])!;

    // 真正的 property，可在两次绑定间更换结果或抛异常；不用假 loader 字段代替访问。
    private static PyInstance Loader(Func<string, object?> read)
    {
        var cls = new PyClass("MemoryLoader");
        foreach (string key in new[] { "_ORIGIN", "get_filename", "is_package", "create_module", "exec_module" })
            cls.SetAttr(key, new PyProperty(PyNativeFunctions.Create(key, ["self"], [null], 1, _ => read(key))));
        PyOps.FinalizeOrdinaryClass(cls);
        return new PyInstance(cls);
    }

    private static PyInstance Truth(Func<bool> action)
    {
        var cls = new PyClass("Token");
        cls.SetAttr("__bool__", PyNativeFunctions.Create("__bool__", ["self"], [null], 1, _ => action()));
        PyOps.FinalizeOrdinaryClass(cls);
        return new PyInstance(cls);
    }

    [Fact]
    public void PublicAliasReturnsRealSpecsAndFreshPackageLists()
    {
        object fn = Function();
        Assert.Same(fn, PyImportlibUtil.CreateAttributes()["spec_from_loader"]);
        Assert.Same(fn, PyModules.Import("importlib.util").GetAttr("spec_from_loader"));
        Assert.Equal("_frozen_importlib", PyObject.GetAttr(fn, "__module__"));
        string name = Fixture.Unique() + ".nested";
        var events = new List<string>();
        object token = Truth(() => { events.Add("truth"); return true; });
        var answer = PyNativeFunctions.Create("answer", ["name"], [null], 1, args =>
        {
            Assert.Same(name, args[0]); events.Add("call"); return token;
        });
        int count = 0;
        var loader = Loader(key =>
        {
            events.Add(key);
            return key switch
            {
                "_ORIGIN" => PyNone.Instance,
                "get_filename" => throw new PyAttributeError(key),
                "is_package" => ++count == 1 ? PyNone.Instance : answer,
                _ => throw new PyRuntimeError("unexpected " + key)
            };
        });
        object spec = PyOps.CallValue(fn, [], ["loader", "name"], [loader, name])!;
        Assert.Equal(new[] { "_ORIGIN", "get_filename", "is_package", "is_package", "call", "truth" }, events);
        Assert.Same(PyModules.ImportAttr("importlib.machinery", "ModuleSpec"), PyObject.TypeOf(spec));
        Assert.Same(loader, PyObject.GetAttr(spec, "loader")); Assert.Same(name, PyObject.GetAttr(spec, "parent"));
        foreach (string key in new[] { "origin", "cached", "loader_state" })
            Assert.Same(PyNone.Instance, PyObject.GetAttr(spec, key));
        Assert.Equal(false, PyObject.GetAttr(spec, "has_location"));
        var path = Assert.IsType<PyList>(PyObject.GetAttr(spec, "submodule_search_locations"));
        Assert.False(PyOps.Truthy(path));
        object second = Make(name, PyNone.Instance, ["is_package"], [true]);
        Assert.NotSame(path, PyObject.GetAttr(second, "submodule_search_locations"));
        object leaf = Make(name, PyNone.Instance);
        Assert.Same(PyNone.Instance, PyObject.GetAttr(leaf, "submodule_search_locations"));
        Assert.Equal(name.Split('.')[0], PyObject.GetAttr(leaf, "parent"));
        Assert.Equal("", PyObject.GetAttr(Make("leaf", PyNone.Instance), "parent"));
        Assert.False(Fixture.Cached(name));
    }

    [Fact]
    public void ExplicitOriginSkipsDefaultAndOnlyFalseValuesProbeForFilename()
    {
        var events = new List<string>();
        var token = Truth(() => { events.Add("truth"); return true; });
        var loader = Loader(key =>
        {
            events.Add(key);
            if (key == "_ORIGIN") return token;
            throw new PyAttributeError(key);
        });
        object implicitOrigin = Make("a.b", loader, ["is_package"], [false]);
        Assert.Same(token, PyObject.GetAttr(implicitOrigin, "origin"));
        Assert.Equal(new[] { "_ORIGIN", "truth" }, events);
        foreach (object origin in new object[] { "", false, 0L, new PyList([]), "memory" })
        {
            events.Clear();
            object spec = Make("a.b", loader, ["origin", "is_package"], [origin, false]);
            Assert.Same(origin, PyObject.GetAttr(spec, "origin"));
            Assert.Equal(PyOps.Truthy(origin) ? Array.Empty<string>() : new[] { "get_filename" }, events);
            Assert.Equal("a", PyObject.GetAttr(spec, "parent"));
        }
    }

    [Theory]
    [InlineData("_ORIGIN")]
    [InlineData("get_filename")]
    [InlineData("is_package")]
    public void ImportErrorOnFirstProbeIsNotAbsence(string failure)
    {
        var expected = new PyImportError(failure);
        object loader = Loader(key => key == failure ? throw expected : throw new PyAttributeError(key));
        Assert.Same(expected, Assert.Throws<PyImportError>(() => Make("pkg", loader)));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void OnlySecondReadOrCallMaySuppressImportError(bool fromCall)
    {
        int reads = 0;
        PyBaseException failure = new PyModuleNotFoundError("absent");
        object loader = Loader(key =>
        {
            if (key != "is_package") throw new PyAttributeError(key);
            if (++reads % 2 == 1) return PyNone.Instance;
            if (!fromCall) throw failure;
            return PyNativeFunctions.Create("answer", ["name"], [null], 1, _ => throw failure);
        });
        Assert.Same(PyNone.Instance, PyObject.GetAttr(Make("a.b", loader), "submodule_search_locations"));
        failure = new PyAttributeError("disappeared");
        Assert.Same(failure, Assert.Throws<PyAttributeError>(() => Make("a.b", loader)));
        failure = new PyValueError("bad result");
        Assert.Same(failure, Assert.Throws<PyValueError>(() => Make("a.b", loader)));
        Assert.Equal(6, reads);
    }

    [Fact]
    public void UserTruthFailuresDoNotBelongToImportErrorHandler()
    {
        var expected = new PyImportError("truth"); int calls = 0;
        var token = Truth(() => { calls++; throw expected; });
        var loader = Loader(key => key == "is_package"
            ? PyNativeFunctions.Create("check", ["name"], [null], 1, _ => token)
            : throw new PyAttributeError(key));
        Assert.Same(expected, Assert.Throws<PyImportError>(() => Make("p", loader, ["origin"], [token])));
        Assert.Same(expected, Assert.Throws<PyImportError>(() => Make("p", loader)));
        Assert.Equal(2, calls);
    }

    [Fact]
    public void FileBranchStopsAfterCheckingPresenceEvenWithExplicitPackage()
    {
        var events = new List<string>();
        var loader = Loader(key =>
        {
            events.Add(key);
            return PyNativeFunctions.Create("forbidden", ["name"], [null], 1,
                _ => throw new PyRuntimeError("must not execute"));
        });
        var error = Assert.Throws<PyNotImplementedError>(() =>
            Make("x", loader, ["origin", "is_package"], ["", false]));
        Assert.Contains("spec_from_loader(): file-location", error.Message);
        Assert.Equal(new[] { "get_filename" }, events);
        object spec = Make("x", loader, ["origin", "is_package"], ["memory", false]);
        Assert.Equal("memory", PyObject.GetAttr(spec, "origin"));
        Assert.Single(events);
    }

    [Fact]
    public void SignatureErrorsPrecedeAnyProtocol()
    {
        object fn = Function(); var loader = Loader(_ => throw new PyRuntimeError("unexpected getter"));
        object?[] argv = ["x", loader, PyNone.Instance];
        Assert.Equal("spec_from_loader() takes 2 positional arguments but 3 were given",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(fn, argv, [], [])).Message);
        Assert.Equal("spec_from_loader() got an unexpected keyword argument 'bad'",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(fn, argv, ["bad"], [true])).Message);
        Assert.Equal("spec_from_loader() got multiple values for argument 'loader'",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(fn, argv, ["loader"], [true])).Message);
        Assert.Equal("spec_from_loader() takes 2 positional arguments but 3 positional arguments (and 1 keyword-only argument) were given",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(fn, argv, ["origin"], [true])).Message);
    }

    [Fact]
    public void RegisteredChildFailureRetryAndWarmCacheRemainIndependent()
    {
        string parent = Fixture.Unique(), child = parent + ".child";
        int parents = 0; var attempts = new List<object?>();
        _ = new Fixture(parent, true, () => parents++);
        _ = new Fixture(child, false, () =>
        {
            Assert.True(PyModules.TryCached(child, out var active));
            Assert.Throws<PyAttributeError>(() => PyModules.Import(parent).GetAttr("child"));
            attempts.Add(active.GetAttr("__spec__"));
            if (attempts.Count == 1) throw new PyValueError("retry");
        });
        object detached = Make(child, PyNone.Instance);
        Assert.False(Fixture.Cached(parent)); Assert.False(Fixture.Cached(child));
        Assert.Equal(0, parents); Assert.Empty(attempts);
        PyModule package = PyModules.Import(parent);
        object? old = package.GetAttr("__spec__");
        Assert.Throws<PyValueError>(() => PyModules.Import(child));
        Assert.False(Fixture.Cached(child)); Assert.Single(attempts);
        Assert.Throws<PyAttributeError>(() => package.GetAttr("child"));
        PyModule result = PyModules.Import(child);
        Assert.NotSame(attempts[0], attempts[1]); Assert.NotSame(detached, attempts[1]);
        Assert.Same(attempts[1], result.GetAttr("__spec__")); Assert.Same(result, package.GetAttr("child"));
        Assert.NotSame(Make(child, PyNone.Instance), attempts[1]);
        Assert.Same(result, PyModules.Import(child)); Assert.Same(attempts[1], Fixture.Find(child));
        Assert.Same(old, package.GetAttr("__spec__")); Assert.Equal(1, parents); Assert.Equal(2, attempts.Count);
    }
}

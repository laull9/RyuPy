// 私有运行时对照：真实注册、循环导入、执行代、逐项发布和动态异常目标。不代表编译器准入。
using RyuPy.Runtime;
using static RyuPy.Runtime.PyModuleInstances;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyOrderedSiblingTests
{
    private readonly string root = "ordered_" + Guid.NewGuid().ToString("N");

    public PyOrderedSiblingTests() => Register("", _ => { });

    private string Register(string part, PyModuleExecute body)
    {
        string name = part == "" ? root : root + "." + part;
        string relative = part == "" ? "__init__.py" : part + ".py";
        PyModules.RegisterInstanceSourceLocated(name, root, relative, 1,
            Path.GetFullPath(Path.Combine("ordered", root, relative)), part == "", body);
        return name;
    }

    private PyModule Get(string part) => PyModules.Import(root + "." + part);
    private static PyDict Globals(PyModule module) => Assert.IsType<PyDict>(module.GetAttr("__dict__"));
    private static string[] Keys(PyModule module) => Globals(module).Keys.Cast<string>().Where(s => !s.StartsWith('_')).ToArray();
    private static void Copy(object context) => ImportOrderedSibling(context, "leaf");

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void CycleMutationHasActualInsertionOrder(bool mutate)
    {
        PyNativeModules.Register();
        PyModule native = PyModules.Import("re");
        Register("other", _ =>
        {
            if (!mutate) return;
            var leaf = Get("leaf");
            Assert.Equal("target", Get("app").GetAttr("keep"));
            Assert.Throws<PyAttributeError>(() => Get("app").GetAttr("a"));
            leaf.SetAttr("c", -1L);
            leaf.SetAttr("gone", -2L);
            PyObject.DelAttr(leaf, "a");
            PyObject.DelAttr(leaf, "gone");
            leaf.SetAttr("a", 1L);
        });
        Register("leaf", state =>
        {
            StoreName(state, "a", 1L);
            Get("other");
            StoreName(state, "b", 2L);
            StoreName(state, "c", 3L);
            StoreName(state, "re", native);
            StoreName(state, "_private", 0L);
        });
        Register("app", state =>
        {
            StoreName(state, "re", new object());
            StoreName(state, "keep", "target");
            Copy(state);
        });
        var app = Get("app");
        Assert.Equal(mutate ? new[] { "re", "keep", "c", "a", "b" } : ["re", "keep", "a", "b", "c"], Keys(app));
        Assert.Same(native, app.GetAttr("re"));
        Assert.Equal(3L, app.GetAttr("c"));
        Assert.Throws<PyAttributeError>(() => app.GetAttr("_private"));
    }

    [Fact]
    public void LiveReReadsBothTheImportedObjectAndItsCurrentAttribute()
    {
        PyNativeModules.Register();
        Register("errors", s => StoreName(s, "error", PyType.Get("ValueError")));
        Register("leaf", s => StoreName(s, "re", Get("errors")));
        Register("app", state =>
        {
            bool Match(PyBaseException error)
            {
                var previous = PyErrors.EnterHandler(error);
                try { return PyErrors.MatchDynamicException(error, PyObject.GetAttr(LoadName(state, "re"), "error")); }
                finally { PyErrors.LeaveHandler(previous); }
            }
            StoreName(state, "re", PyModules.Import("re"));
            Assert.True(Match(new PyRegexError("bad", "", 0)));
            Copy(state);
            Assert.Same(Get("errors"), LoadName(state, "re"));
            Assert.True(Match(new PyValueError("bad")));
            Assert.False(Match(new PyTypeError("bad")));
            Get("errors").SetAttr("error", PyType.Get("TypeError"));
            Assert.False(Match(new PyValueError("bad")));
            Assert.True(Match(new PyTypeError("bad")));
            PyObject.DelAttr(Get("errors"), "error");
            Assert.Throws<PyAttributeError>(() => Match(new PyValueError("bad")));
        });
        Get("app");
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void ExplicitReadsNamesAndValuesOneByOne(bool tuple)
    {
        object?[] names = ["_secret", "first", "first", "tail"];
        var live = new PyList(names);
        Register("leaf", s =>
        {
            StoreName(s, "first", 1L);
            StoreName(s, "_secret", 2L);
            StoreName(s, "tail", 3L);
            StoreName(s, "__all__", tuple ? new PyTuple(names) : live);
        });
        Register("app", state =>
        {
            var app = Get("app");
            var cursor = new OrderedSibling(state, "leaf");
            Assert.Empty(Keys(app));
            Assert.True(cursor.PublishNext());
            Assert.Equal(2L, app.GetAttr("_secret"));
            Assert.True(cursor.PublishNext());
            Assert.Equal(1L, app.GetAttr("first"));
            Get("leaf").SetAttr("first", 7L);
            Assert.True(cursor.PublishNext());
            Assert.Equal(7L, app.GetAttr("first"));
            Get("leaf").SetAttr("tail", 8L);
            if (!tuple)
            {
                live.SetItem(3, "_secret");
                Get("leaf").SetAttr("_secret", 9L);
                live.Append("tail");
                Assert.True(cursor.PublishNext());
                Assert.Equal(9L, app.GetAttr("_secret"));
            }
            Assert.True(cursor.PublishNext());
            Assert.False(cursor.PublishNext());
            Assert.Equal(8L, app.GetAttr("tail"));
            Assert.Equal(new[] { "first", "tail" }, Keys(app));
        });
        Get("app");
    }

    [Fact]
    public void ImplicitTakesKeysOnlyAndThenReadsValues()
    {
        Register("leaf", s => { StoreName(s, "a", 1L); StoreName(s, "b", 2L); });
        Register("app", state =>
        {
            var cursor = new OrderedSibling(state, "leaf");
            Assert.True(cursor.PublishNext());
            Assert.Equal(new[] { "a" }, Keys(Get("app")));
            Get("leaf").SetAttr("b", 9L);
            Get("leaf").SetAttr("c", 3L);
            Assert.True(cursor.PublishNext());
            Assert.Equal(9L, LoadName(state, "b"));
            Assert.False(cursor.PublishNext());
            Assert.Equal(new[] { "a", "b" }, Keys(Get("app")));
            Copy(state);
            Assert.Equal(3L, LoadName(state, "c"));
        });
        Get("app");
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void ExplicitInvalidOrMissingItemPreservesPrefix(bool invalid)
    {
        Register("leaf", s =>
        {
            StoreName(s, "first", 1L);
            StoreName(s, "_secret", 2L);
            StoreName(s, "tail", 3L);
            StoreName(s, "__all__", new PyList(["_secret", "first", "first", invalid ? 42L : "lost", "tail"]));
        });
        Register("app", state =>
        {
            if (invalid)
                Assert.Equal($"Item in {root}.leaf.__all__ must be str, not int",
                    Assert.Throws<PyTypeError>(() => Copy(state)).Message);
            else
            {
                var missing = Assert.Throws<PyAttributeError>(() => Copy(state));
                Assert.Equal($"module '{root}.leaf' has no attribute 'lost'", missing.Message);
                Assert.Equal("lost", missing.UserAttributes["name"]);
                Assert.Same(Get("leaf"), missing.UserAttributes["obj"]);
            }
            Assert.Equal(2L, LoadName(state, "_secret"));
            Assert.Equal(1L, LoadName(state, "first"));
            Assert.Equal(new[] { "first" }, Keys(Get("app")));
        });
        Get("app");
    }

    [Theory]
    [InlineData("__getattr__")]
    [InlineData("__path__")]
    [InlineData("__class__")]
    [InlineData("__all__")]
    public void UnsupportedProtocolDeniesBeforeFirstPublication(string key)
    {
        Register("leaf", s =>
        {
            StoreName(s, "one", 1L);
            StoreName(s, "__all__", new PyList(["one", "mutate", "one", "last"]));
            StoreName(s, key, new object());
        });
        Register("app", state =>
        {
            Assert.Throws<PyNotImplementedError>(() => Copy(state));
            Assert.Empty(Keys(Get("app")));
        });
        Get("app");
    }

    [Fact]
    public void SameDictDifferentCodeAndUncachedContextDeniedBeforeImport()
    {
        int imports = 0;
        Register("leaf", s => { imports++; StoreName(s, "written", 1L); });
        var code = (PyCompiledModuleCode)CaptureRegisteredCode(Register("other", Copy));
        var app = Register("app", state =>
        {
            Assert.Throws<PyNotImplementedError>(() => Execute(code, Get("app")));
            Assert.Empty(Keys(Get("app")));
            Assert.Equal(0, imports);
            Copy(state);
        });
        Assert.Throws<PyNotImplementedError>(() => Execute(code, Create(app)));
        Get("app");
        Assert.Equal(1, imports);
    }

    [Fact]
    public void FailedGenerationCannotUseNewDictionaryOrLeaveOldContextActive()
    {
        int attempts = 0;
        object? old = null;
        PyModule? escaped = null;
        Register("leaf", state =>
        {
            if (++attempts == 1)
            {
                escaped = Get("leaf");
                StoreName(state, "old", 1L);
                throw new PyValueError("source");
            }
            StoreName(state, "fresh", 2L);
        });
        Register("app", state =>
        {
            if (old is null) old = state;
            else
            {
                Assert.Throws<PyNotImplementedError>(() => Copy(old));
                Assert.Empty(Keys(Get("app")));
            }
            Copy(state);
        });
        Assert.Equal("source", Assert.Throws<PyValueError>(() => Get("app")).Message);
        Assert.Throws<PyNotImplementedError>(() => Copy(old!));
        Assert.Equal(new[] { "fresh" }, Keys(Get("app")));
        Assert.NotSame(escaped, Get("leaf"));
        escaped!.SetAttr("fresh", 99L);
        Assert.Equal(2L, Get("app").GetAttr("fresh"));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void SourceBodyCannotSwitchRegistrationBeforePublication(bool caller)
    {
        Register("leaf", state =>
        {
            StoreName(state, "written", 1L);
            Register(caller ? "app" : "leaf", _ => { });
        });
        Register("app", state =>
        {
            Assert.Throws<PyNotImplementedError>(() => Copy(state));
            Assert.Empty(Keys(Get("app")));
        });
        Get("app");
    }

    [Theory]
    [InlineData("parent")]
    [InlineData("caller")]
    [InlineData("source")]
    [InlineData("source-after-import")]
    [InlineData("caller-after-import")]
    public void OriginFailuresDoNotPublish(string mode)
    {
        int ran = 0;
        Register("leaf", state =>
        {
            ran++;
            StoreName(state, "first", 1L);
            if (mode == "source-after-import") Globals(Get("leaf")).Set(5L, "key");
            if (mode == "caller-after-import") Globals(Get("app")).Set(5L, "key");
        });
        Register("app", state =>
        {
            if (mode == "parent") Register("", _ => { });
            if (mode == "caller") Globals(Get("app")).Set(5L, "key");
            if (mode == "source")
            {
                Get("leaf");
                Register("leaf", _ => throw new Exception("must not execute stale registration"));
            }
            Assert.Throws<PyNotImplementedError>(() => Copy(state));
            Assert.False(Globals(Get("app")).TryGet("first", out _));
            Assert.Equal(mode is "caller" or "parent" ? 0 : 1, ran);
        });
        Get("app");
    }

    [Fact]
    public void PackageRootMayConsumeSiblingDuringItsOwnInitialization()
    {
        Register("leaf", s => StoreName(s, "first", 42L));
        Register("", Copy);
        var package = PyModules.Import(root);
        Assert.Equal(42L, package.GetAttr("first"));
        Assert.Equal(new[] { "leaf", "first" }, Keys(package));
    }

    [Fact]
    public void HookAddedBetweenReadsCannotSilentlyChangeDispatch()
    {
        Register("leaf", s => { StoreName(s, "a", 1L); StoreName(s, "b", 2L); });
        Register("app", state =>
        {
            var cursor = new OrderedSibling(state, "leaf");
            Assert.True(cursor.PublishNext());
            Get("leaf").SetAttr("__getattr__", new object());
            Assert.Throws<PyNotImplementedError>(() => cursor.PublishNext());
            Assert.False(cursor.PublishNext());
            Assert.Equal(new[] { "a" }, Keys(Get("app")));
        });
        Get("app");
    }
}

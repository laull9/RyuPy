// 实例星号边只读普通模块；不把一次成功、同名或重复的注册当作唯一实例证明。
using System;
using System.Linq;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class InstanceStarTests
{
    private static string Install(Action<object, string> target, Action<object, string> child)
    {
        string owner = "edge_" + Guid.NewGuid().ToString("N");
        PyModules.RegisterInstanceSourceLocated(owner, owner, "p/__init__.py", 1,
            "/virtual/" + owner + "/__init__.py", true, c => target(c, owner));
        PyModules.RegisterInstanceSourceLocated(owner + ".leaf", owner, "p/leaf.py", 1,
            "/virtual/" + owner + "/leaf.py", false, c => child(c, owner));
        return owner;
    }

    [Fact]
    public void SnapshotKeepsOrderIdentityAndFreshImportsOnly()
    {
        object shared = new PyList([]);
        string owner = Install(
            (c, p) => PyModuleInstances.ImportInstanceStar(c, p, p + ".leaf"),
            (c, _) =>
            {
                PyModuleInstances.StoreName(c, "z", shared);
                PyModuleInstances.StoreName(c, "_hidden", 1L);
                PyModuleInstances.StoreName(c, "a", shared);
            });
        var package = PyModules.Import(owner);
        var leaf = PyModules.Import(owner + ".leaf");
        Assert.Same(leaf, package.GetAttr("leaf"));
        Assert.Same(shared, package.GetAttr("a"));
        Assert.Same(shared, package.GetAttr("z"));
        var keys = Assert.IsType<PyDict>(package.GetAttr("__dict__")).Keys.Cast<string>();
        Assert.Equal(new[] { "leaf", "z", "a" }, keys.Where(k => !k.StartsWith('_')));
        leaf.SetAttr("new", 3L); leaf.SetAttr("z", 2L);
        Assert.Same(shared, package.GetAttr("z"));
        Assert.Throws<PyAttributeError>(() => package.GetAttr("new"));
        Assert.Throws<PyAttributeError>(() => package.GetAttr("_hidden"));
    }

    [Theory]
    [InlineData("__all__")]
    [InlineData("__getattr__")]
    [InlineData("__path__")]
    [InlineData("leaf")]
    [InlineData("overlap")]
    public void RefuseProtocolAndAnyOverlapBeforeFirstWrite(string key)
    {
        PyDict? seen = null;
        string owner = Install((c, p) =>
        {
            seen = Assert.IsType<PyDict>(PyModules.Import(p).GetAttr("__dict__"));
            PyModuleInstances.StoreName(c, "overlap", 18L);
            PyModuleInstances.ImportInstanceStar(c, p, p + ".leaf");
        }, (c, _) =>
        {
            PyModuleInstances.StoreName(c, "first", true);
            PyModuleInstances.StoreName(c, key, 8L);
        });
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(owner));
        Assert.NotNull(seen);
        Assert.False(seen.TryGet("first", out _));
        Assert.True(seen.TryGet("overlap", out var old));
        Assert.Equal(18L, old);
        Assert.False(PyModules.TryCached(owner, out _));
        Assert.True(PyModules.TryCached(owner + ".leaf", out _));
    }

    [Fact]
    public void SameNameUncachedInstanceAndStaleContextCannotPublish()
    {
        object? stale = null;
        int starts = 0;
        string owner = Install((c, p) =>
        {
            if (stale is null) { stale = c; throw new PyValueError("first"); }
            Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ImportInstanceStar(stale, p, p + ".leaf"));
            Assert.Equal(0, starts);
            PyModuleInstances.ImportInstanceStar(c, p, p + ".leaf");
        }, (_, _) => starts++);
        Assert.Throws<PyValueError>(() => PyModules.Import(owner));
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.Execute(PyModuleInstances.Create(owner)));
        PyModules.Import(owner);
        Assert.Equal(1, starts);
    }

    [Fact]
    public void FailedTargetKeepsWritesAndRetryReadsSameChildWithFreshKeys()
    {
        PyModule? previous = null;
        int starts = 0;
        string owner = Install((c, p) =>
        {
            PyModuleInstances.ImportInstanceStar(c, p, p + ".leaf");
            if (previous is null)
            {
                previous = PyModules.Import(p);
                throw new PyValueError("after star");
            }
        }, (c, _) => { starts++; PyModuleInstances.StoreName(c, "a", 1L); });
        Assert.Throws<PyValueError>(() => PyModules.Import(owner));
        Assert.False(PyModules.TryCached(owner, out _));
        Assert.True(PyModules.TryCached(owner + ".leaf", out var leaf));
        leaf.SetAttr("a", 2L);
        leaf.SetAttr("added", 3L);
        var current = PyModules.Import(owner);
        Assert.NotNull(previous);
        Assert.NotSame(previous, current);
        Assert.Equal(1L, previous.GetAttr("a"));
        Assert.Equal(2L, current.GetAttr("a"));
        Assert.Equal(3L, current.GetAttr("added"));
        Assert.Throws<PyAttributeError>(() => previous.GetAttr("added"));
        Assert.Throws<PyAttributeError>(() => current.GetAttr("leaf"));
        Assert.Equal(1, starts);
    }

    [Fact]
    public void ReentrantReadCannotPublishInitializingSource()
    {
        object? active = null;
        string owner = Install((c, p) =>
        {
            active = c;
            PyModuleInstances.ImportInstanceStar(c, p, p + ".leaf");
        }, (c, p) =>
        {
            PyModuleInstances.StoreName(c, "early", 1L);
            PyModuleInstances.ImportInstanceStar(active!, p, p + ".leaf");
        });
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(owner));
        Assert.False(PyModules.TryCached(owner, out _));
        Assert.False(PyModules.TryCached(owner + ".leaf", out _));
    }

    private sealed class NoEquality : PyInstance
    {
        internal NoEquality() : base(new PyClass("Marker")) { }
        public override bool Equals(object? obj) => throw new InvalidOperationException("value equality");
        public override int GetHashCode() => throw new InvalidOperationException("value hash");
    }

    private sealed class TupleChild : PyTuple
    {
        internal TupleChild() : base([1L]) { }
    }

    [Fact]
    public void OverlapKeepsIdentitySlotsAndSourceOwnedNewValues()
    {
        var same = new NoEquality();
        var instance = new PyInstance(new PyClass("Invoice"));
        var definition = new PyClass("Receipt");
        var typing = PyTyping.OriginalForm("List");
        var root = PyAbc.RootType("Mapping");
        var oldTuple = new PyTuple([PyType.Get("int"), PyType.Get("bool")]);
        var newTuple = new PyTuple([PyType.Get("int"), PyType.Get("bool")]);
        string owner = Install((c, p) =>
        {
            PyModuleInstances.StoreName(c, "body", 42L);
            PyModuleInstances.StoreName(c, "same", same);
            PyModuleInstances.StoreName(c, "abc", root);
            PyModuleInstances.StoreName(c, "pair", oldTuple);
            PyModuleInstances.StoreName(c, "type", typing);
            PyModuleInstances.StoreName(c, "definition", "prior");
            var globals = Assert.IsType<PyDict>(PyModules.Import(p).GetAttr("__dict__"));
            long before = globals.Version;
            PyModuleInstances.ImportInstanceStarWithStableOverlap(c, p, p + ".leaf");
            // 新挂接 leaf，新增 head/tail；未删除或重新插入既有槽。
            Assert.Equal(before + 3, globals.Version);
        }, (c, _) =>
        {
            PyModuleInstances.StoreName(c, "head", 1L);
            PyModuleInstances.StoreName(c, "same", same);
            PyModuleInstances.StoreName(c, "definition", definition);
            PyModuleInstances.StoreName(c, "type", root);
            PyModuleInstances.StoreName(c, "pair", newTuple);
            PyModuleInstances.StoreName(c, "abc", typing);
            PyModuleInstances.StoreName(c, "body", instance);
            PyModuleInstances.StoreName(c, "tail", 2L);
        });
        var package = PyModules.Import(owner);
        var leaf = PyModules.Import(owner + ".leaf");
        var keys = Assert.IsType<PyDict>(package.GetAttr("__dict__")).Keys.Cast<string>();
        Assert.Equal(new[] { "body", "same", "abc", "pair", "type", "definition", "leaf", "head", "tail" },
            keys.Where(k => !k.StartsWith('_')));
        Assert.Same(leaf, package.GetAttr("leaf"));
        Assert.Same(same, package.GetAttr("same"));
        Assert.Same(instance, package.GetAttr("body"));
        Assert.Same(definition, package.GetAttr("definition"));
        Assert.Same(typing, package.GetAttr("abc"));
        Assert.Same(root, package.GetAttr("type"));
        Assert.Same(newTuple, package.GetAttr("pair"));
        leaf.SetAttr("body", 100L);
        Assert.Same(instance, package.GetAttr("body"));
    }

    [Fact]
    public void UnsafeOldValueRefusesEntireEdgeBeforeAnyStarWrite()
    {
        _ = PyTyping.OriginalForm("List");
        _ = PyAbc.RootType("Mapping");
        object[] unsafeValues = [new NoEquality(), new PyClass("Mapping"), new PyTypingForm("List"),
            new PyList([]), new PyDict(), new TupleChild(), new PyTuple([new NoEquality()]),
            new PyTuple([new PyTuple([1L])])];
        foreach (var old in unsafeValues)
        {
            PyDict? globals = null;
            string owner = Install((c, p) =>
            {
                globals = Assert.IsType<PyDict>(PyModules.Import(p).GetAttr("__dict__"));
                PyModuleInstances.StoreName(c, "early", 0L);
                PyModuleInstances.StoreName(c, "late", old);
                PyModuleInstances.ImportInstanceStarWithStableOverlap(c, p, p + ".leaf");
            }, (c, _) =>
            {
                PyModuleInstances.StoreName(c, "early", 1L);
                PyModuleInstances.StoreName(c, "new", 2L);
                PyModuleInstances.StoreName(c, "late", new NoEquality());
            });
            var ex = Assert.Throws<PyNotImplementedError>(() => PyModules.Import(owner));
            Assert.Contains("unsafe old", ex.Message);
            Assert.NotNull(globals);
            Assert.Same(old, globals.Get("late"));
            Assert.Equal(0L, globals.Get("early"));
            Assert.False(globals.TryGet("new", out _));
            Assert.False(PyModules.TryCached(owner, out _));
            Assert.True(PyModules.TryCached(owner + ".leaf", out _));
        }
    }

    [Fact]
    public void OldChildBindingRefusesBeforeImportCanReplaceIt()
    {
        int starts = 0;
        string owner = Install((c, p) =>
        {
            PyModuleInstances.StoreName(c, "leaf", new NoEquality());
            PyModuleInstances.ImportInstanceStarWithStableOverlap(c, p, p + ".leaf");
        }, (_, _) => starts++);
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(owner));
        Assert.Equal(0, starts);
        Assert.False(PyModules.TryCached(owner + ".leaf", out _));
    }
}

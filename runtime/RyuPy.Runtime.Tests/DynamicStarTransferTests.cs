// 只测试未接入默认路径的原生实例字典传输，源代码登记、缓存代际和导出时点分别验证。
using System;
using System.Collections.Generic;
using System.Linq;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class DynamicStarTransferTests
{
    private static void Register(string n, PyModuleExecute f) =>
        PyModules.RegisterInstanceSourceLocated(n, "", n + ".py", 1, "/virtual/" + n + ".py", false, f);

    private sealed class Pair
    {
        internal readonly string To = "dst_" + Guid.NewGuid().ToString("N");
        internal readonly string From = "src_" + Guid.NewGuid().ToString("N");
        internal readonly PyDynamicStarTransfer Edge;
        internal Pair(Action<object, Pair> dst, Action<object, Pair> src)
        {
            Register(To, c => dst(c, this));
            Register(From, c => src(c, this));
            Edge = new(To, From);
        }
        internal PyModule Run() => PyModules.Import(To);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void LateBadKeyKeepsItsPublishedPrefix(bool named)
    {
        PyDict? target = null;
        var pair = new Pair((ctx, p) =>
        {
            target = Assert.IsType<PyDict>(PyModules.Import(p.To).GetAttr("__dict__"));
            target.Set("last", "old");
            p.Edge.Apply(ctx, PyModules.Import(p.From));
        }, (ctx, p) =>
        {
            var src = Assert.IsType<PyDict>(PyModules.Import(p.From).GetAttr("__dict__"));
            if (named) src.Set("__all__", new PyList(["first", 23L, "last"]));
            src.Set("first", 4L);
            if (!named) src.Set(23L, "bad");
            src.Set("last", 5L);
        });
        var error = Assert.Throws<PyTypeError>(() => pair.Run());
        Assert.Equal((named ? "Item in " + pair.From + ".__all__" : "Key in " + pair.From + ".__dict__")
            + " must be str, not int", error.Message);
        Assert.NotNull(target);
        Assert.Equal(4L, target.Get("first"));
        Assert.Equal("old", target.Get("last"));
        Assert.Equal(new object?[] { "last", "first" }, target.Keys.Where(k => k is string s && !s.StartsWith('_')));
        Assert.False(PyModules.TryCached(pair.To, out _));
        Assert.True(PyModules.TryCached(pair.From, out _));
    }

    [Fact]
    public void MissingAttributeDoesNotUndoPrivateWriteAndRetryReadsNewList()
    {
        PyDict? old = null;
        int inits = 0;
        var pair = new Pair((ctx, p) =>
        {
            old ??= Assert.IsType<PyDict>(PyModules.Import(p.To).GetAttr("__dict__"));
            PyModuleInstances.StoreName(ctx, "last", 0L);
            p.Edge.Apply(ctx, PyModules.Import(p.From));
        }, (ctx, _) =>
        {
            inits++;
            PyModuleInstances.StoreName(ctx, "_private", 8L);
            PyModuleInstances.StoreName(ctx, "last", 9L);
            PyModuleInstances.StoreName(ctx, "__all__", new PyTuple(["_private", "absent", "last"]));
        });
        var error = Assert.Throws<PyAttributeError>(() => pair.Run());
        Assert.Equal($"module '{pair.From}' has no attribute 'absent'", error.Message);
        Assert.Equal(8L, old!.Get("_private"));
        Assert.Equal(0L, old.Get("last"));
        PyModules.Import(pair.From).SetAttr("__all__", new PyList(["last", "_private", "last"]));
        var fresh = pair.Run();
        Assert.Equal(1, inits);
        Assert.Equal(9L, fresh.GetAttr("last"));
        Assert.Equal(8L, fresh.GetAttr("_private"));
        Assert.Equal(0L, old.Get("last"));
    }

    [Fact]
    public void IndexedNamesReadLiveValuesAndNeverIterateOrCaptureLength()
    {
        var events = new List<long>();
        var pair = new Pair((ctx, p) => p.Edge.Apply(ctx, PyModules.Import(p.From)), (ctx, p) =>
        {
            var cls = (PyClass)PyOps.MakeClass("Names", [], null);
            cls.SetAttr("__iter__", PyNone.Instance);
            cls.SetAttr("__getitem__", new PyFunction("get",
                PySignature.Create("get", ["self", "index"], ["pos", "pos"], ["0", "0"]),
                (_, args, _, _) =>
                {
                    long index = (long)args[1]!;
                    events.Add(index);
                    if (index == 0) return "one";
                    if (index == 1)
                    {
                        var target = PyModules.Import(p.To);
                        Assert.Equal(1L, target.GetAttr("one"));
                        PyModuleInstances.StoreName(ctx, "two", 77L);
                        PyModuleInstances.StoreName(ctx, "__all__", new PyTuple([]));
                        return "two";
                    }
                    throw new PyIndexError("end");
                }, []));
            PyModuleInstances.StoreName(ctx, "one", 1L);
            PyModuleInstances.StoreName(ctx, "two", 2L);
            PyModuleInstances.StoreName(ctx, "__all__", cls.Invoke([], [], []));
        });
        var target = pair.Run();
        Assert.Equal(new long[] { 0, 1, 2 }, events);
        Assert.Equal(77L, target.GetAttr("two"));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void LaterSequenceFailureOrCodeReplacementPreservesPrefix(bool replace)
    {
        var original = new PyStopIteration("marker");
        PyDict? target = null;
        var pair = new Pair((ctx, p) =>
        {
            target = Assert.IsType<PyDict>(PyModules.Import(p.To).GetAttr("__dict__"));
            p.Edge.Apply(ctx, PyModules.Import(p.From));
        }, (ctx, p) =>
        {
            var cls = (PyClass)PyOps.MakeClass("ExportOrder", [], null);
            cls.SetAttr("__getitem__", new PyFunction("get",
                PySignature.Create("get", ["self", "i"], ["pos", "pos"], ["0", "0"]),
                (_, args, _, _) =>
                {
                    if ((long)args[1]! == 0) return "first";
                    if (!replace) throw original;
                    // 重新登记同名新代码；缓存中的旧实例仍在，但不再对这条边有权威。
                    Register(p.From, _ => { });
                    return "never";
                }, []));
            PyModuleInstances.StoreName(ctx, "first", 4L);
            PyModuleInstances.StoreName(ctx, "never", 9L);
            PyModuleInstances.StoreName(ctx, "__all__", cls.Invoke([], [], []));
        });
        if (replace) Assert.Throws<PyNotImplementedError>(() => pair.Run());
        else Assert.Same(original, Assert.Throws<PyStopIteration>(() => pair.Run()));
        Assert.NotNull(target);
        Assert.Equal(4L, target.Get("first"));
        Assert.False(target.TryGet("never", out _));
    }

    [Fact]
    public void SameNameUncachedAndWrongContextDoNotGrantOwnership()
    {
        var pair = new Pair((ctx, p) =>
        {
            var real = PyModules.Import(p.From);
            var forged = PyModuleInstances.Create(p.From);
            Assert.Throws<PyNotImplementedError>(() => p.Edge.Apply(ctx, forged));
            Assert.Throws<PyNotImplementedError>(() => p.Edge.Apply(new object(), real));
            p.Edge.Apply(ctx, real);
        }, (ctx, _) => PyModuleInstances.StoreName(ctx, "x", 3L));
        Assert.Equal(3L, pair.Run().GetAttr("x"));
        Assert.Throws<PyNotImplementedError>(() => new PyDynamicStarTransfer(pair.To, pair.From));
    }
}

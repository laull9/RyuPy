// attrgetter 的路径快照、反复调用与失败顺序；不需要运行时反射或目标缓存。
using System;
using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyAttrGetterTests
{
    private static object? Make(params object?[] names) =>
        PyOps.CallValue(PyOperator.CreateAttributes()["attrgetter"], names, [], []);

    private sealed class Probe(Func<string, object?> read) : PyNativeObject
    {
        public override string TypeName => "probe";
        public override object? GetAttr(string name) => read(name);
    }

    [Fact]
    public void EveryPathStartsAtRootAndGetterCanReenter()
    {
        var calls = new List<string>();
        var mark = new object();
        object?[] paths = ["a.b", "a.b"];
        object? get = Make(paths);
        paths[0] = "forged";
        var leaf = new Probe(name => { calls.Add(name); return mark; });
        var root = new Probe(name => { calls.Add(name); return leaf; });
        PyTuple? nested = null;
        var outer = new Probe(name =>
        {
            calls.Add("outer." + name);
            nested ??= Assert.IsType<PyTuple>(PyOps.CallValue(get, [root], [], []));
            return leaf;
        });
        var result = Assert.IsType<PyTuple>(PyOps.CallValue(get, [outer], [], []));
        Assert.NotSame(nested, result);
        Assert.Equal(new[] { "outer.a", "a", "b", "a", "b", "b", "outer.a", "b" }, calls);
        Assert.All(result.Items, value => Assert.Same(mark, value));
    }

    [Fact]
    public void GetterFailureStopsReadsAndDoesNotPoisonLaterCalls()
    {
        var failure = new PyValueError("probe");
        int count = 0;
        var target = new Probe(_ => ++count == 2 ? throw failure : count);
        var get = Make("one", "two", "three");
        Assert.Same(failure, Assert.Throws<PyValueError>(() => PyOps.CallValue(get, [target], [], [])));
        Assert.Equal(2, count);
        var values = Assert.IsType<PyTuple>(PyOps.CallValue(get, [target], [], []));
        Assert.Equal(new object?[] { 3, 4, 5 }, values.Items);
    }

    [Fact]
    public void DottedPathsPreserveUnicodeBoundariesAndEmptyComponents()
    {
        string input = PyUnicodePoints.FromPoints("\0.\0\ud800\0\udc00\0.");
        var names = new List<string>();
        Probe? root = null;
        root = new Probe(name => { names.Add(name); return root; });
        Assert.Same(root, PyOps.CallValue(Make(input), [root], [], []));
        Assert.Equal(3, names.Count);
        Assert.Equal("", names[0]);
        Assert.Equal("\0\ud800\0\udc00", PyUnicodePoints.Points(names[1]));
        Assert.Equal("", names[2]);
    }

    [Fact]
    public void UnsupportedPathIdentityAndTypeImpostorsAreRejected()
    {
        var text = new PyStringInstance(new PyClass("Text"), "name");
        Assert.Throws<PyNotImplementedError>(() => Make(text));
        var fake = new PyInstance(new PyClass("attrgetter"));
        Assert.Throws<PyTypeError>(() => Make(fake));
        var root = PyOperator.CreateAttributes()["attrgetter"];
        var call = PyObject.GetAttr(root, "__call__");
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(call, [fake, 12L], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(call, [], [], []));
    }
}

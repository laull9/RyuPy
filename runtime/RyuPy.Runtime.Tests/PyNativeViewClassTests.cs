// 显式视图 ABI 的真实引用与冷类图对照；不是整个外部包的编译准入。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyNativeViewClassTests
{
    private static void Module(Action body)
    {
        var code = PyTraceback.CreateCodeSource("data", "data.py", _ => "data");
        long depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin("data.py", "<module>", PyTraceback.CreateModuleExecutionSourceWithCode(code, null));
            body();
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    private static PyClass Prepare(string name, string proof, params object?[] bases) =>
        (PyClass)PyOps.PrepareNativeViewClass(name, bases, proof);

    private static PyClass Complete(PyClass cls, params object?[] slots)
    {
        cls.SetAttr("__slots__", new PyTuple(slots));
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void RealOrderedBasesAndInheritedSlotsRemainObservable() => Module(() =>
    {
        var mapping = PyAbc.RootType("Mapping");
        var set = PyAbc.RootType("Set");
        var pair = Complete(Prepare("Pair", "abc:Mapping,Set", mapping, set), "_data");
        var reverse = Complete(Prepare("Reverse", "abc:Set,Mapping", set, mapping), "_source");
        var middle = Complete(Prepare("Middle", "local:Reverse", reverse));
        var end = Complete(Prepare("End", "local:Middle", middle));
        Assert.True(pair.TryLookup("__eq__", out var owner, out _));
        Assert.Same(mapping, owner);
        Assert.True(end.TryLookup("__eq__", out owner, out _));
        Assert.Same(set, owner);
        Assert.True(end.TryLookup("_source", out owner, out _));
        Assert.Same(reverse, owner);
        Assert.True(end.IsSubclassOf(mapping));
        Assert.True(end.IsSubclassOf(set));
    });

    [Fact]
    public void CanonicalAndLocalAuthoritiesAreNotInterchangeable() => Module(() =>
    {
        var mapping = PyAbc.RootType("Mapping");
        var set = PyAbc.RootType("Set");
        var a = Prepare("A", "abc:Mapping", mapping);
        Assert.Throws<PyNotImplementedError>(() => Prepare("B", "local:A", a));
        Complete(a);
        Assert.Throws<PyNotImplementedError>(() => Prepare("X", "abc:Mapping", a));
        Assert.Throws<PyNotImplementedError>(() => Prepare("X", "local:A", mapping));
        Assert.Throws<PyNotImplementedError>(() => Prepare("X", "abc:Mapping,Set", set, mapping));
        Assert.Throws<PyNotImplementedError>(() => Prepare("X", "abc:Mapping,Mapping", mapping, mapping));
        Assert.Throws<PyNotImplementedError>(() => Prepare("X", "abc:Mapping", new PyClass("Mapping")));
        Assert.Throws<PyNotImplementedError>(() => Prepare("X", "abc:Set", PyAbc.RootType("MutableSet")));
        Module(() => Assert.Throws<PyNotImplementedError>(() => Prepare("B", "local:A", a)));
        Assert.Throws<PyNotImplementedError>(() => PyAbc.GuardNativeSequenceBases(new PyClass("Child"), [a]));
    });

    [Fact]
    public void InvalidViewStorageCannotPublishOrEraseAClassMember() => Module(() =>
    {
        var root = PyAbc.RootType("Mapping");
        foreach (var name in new[] { "__dict__", "__private", "9bad", "a-b" })
            Assert.Throws<PyNotImplementedError>(() => Complete(Prepare("A", "abc:Mapping", root), name));
        var conflict = Prepare("A", "abc:Mapping", root);
        conflict.SetAttr("payload", 9L);
        Assert.Throws<PyValueError>(() => Complete(conflict, "payload"));
        Assert.Equal(9L, conflict.Attributes["payload"]);
        var valid = Prepare("A", "abc:Mapping", root);
        var slots = new PyTuple(["payload"]);
        valid.SetAttr("__slots__", slots);
        PyOps.FinalizeOrdinaryClass(valid);
        Assert.Same(slots, valid.Attributes["__slots__"]);
        Assert.Throws<PyNotImplementedError>(() => Complete(Prepare("B", "local:A", valid), "payload"));
        Complete(Prepare("B", "local:A", valid));
    });

    [Fact]
    public void DuplicateSlotsAndInheritedDictionaryFollowTheLayoutContract() => Module(() =>
    {
        var root = PyAbc.RootType("Mapping");
        var bad = Prepare("Parent", "abc:Mapping", root);
        Assert.Throws<PyNotImplementedError>(() => Complete(bad, "value", "value"));
        Assert.False(bad.Attributes.ContainsKey("value"));
        var parent = Prepare("Parent", "abc:Mapping", root);
        PyOps.FinalizeOrdinaryClass(parent);
        Assert.True(parent.HasInstanceDictionary);
        var withField = Complete(Prepare("WithField", "local:Parent", parent), "field");
        Assert.True(withField.HasInstanceDictionary);
        var closed = Complete(Prepare("Closed", "abc:Mapping", root), "field");
        Assert.False(closed.HasInstanceDictionary);
        Assert.False(Complete(Prepare("StillClosed", "local:Closed", closed)).HasInstanceDictionary);
        var reopened = Prepare("Reopened", "local:Closed", closed);
        PyOps.FinalizeOrdinaryClass(reopened);
        Assert.True(reopened.HasInstanceDictionary);
    });
}

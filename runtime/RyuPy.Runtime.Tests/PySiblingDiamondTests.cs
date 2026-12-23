using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PySiblingDiamondTests
{
    private static PyClass Prepare(string name, string keys = "", params object?[] bases) =>
        (PyClass)PyOps.PrepareSiblingClass(name, bases, keys);

    private static PyClass Member(string name, string keys = "", params object?[] bases)
    {
        PyClass cls = Prepare(name, keys, bases);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    private static readonly object Code = PyTraceback.CreateCodeSource("same", "same.py", _ => "same");

    private static void InModule(Action body, object? code = null)
    {
        var depth = PyTraceback.CaptureDepth();
        var token = PyTraceback.CreateModuleExecutionSourceWithCode(code ?? Code, null);
        try
        {
            PyTraceback.PushFrameWithOrigin("same.py", "<module>", token);
            body();
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    [Fact]
    public void NoAmbientAuthorityEvenForTheRoot()
    {
        Assert.Equal(0, PyTraceback.CaptureDepth());
        Assert.Throws<PyNotImplementedError>(() => Prepare("Root"));
        var depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin("same.py", "<module>", PyTraceback.CreateModuleExecutionSource("same"));
            Assert.Throws<PyNotImplementedError>(() => Prepare("Root"));
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    [Fact]
    public void RequiresActualSameExecutionParentsAndFreezesC3() => InModule(() =>
    {
        var top = Member("Top");
        var parent = Member("Parent", "Top", top);
        var left = Member("Left", "Parent", parent);
        var right = Member("Right", "Parent", parent);
        var other = Member("Other", "Parent", parent);
        right.SetAttr("key", "right");
        parent.SetAttr("key", "parent");
        var fake = (PyClass)PyOps.MakeClass("Right", [parent], null);
        fake.SetAttr("__module__", "same");
        PyOps.FinalizeOrdinaryClass(fake);
        foreach (object wrong in new object[] { left, other, fake, PyType.Get("dict"), PyAbc.RootType("Sequence") })
            Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Left,Right", left, wrong));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Right,Left", left, right));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Left,Left", left, left));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Parent,Left", parent, left));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Left", left));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Top"));
        InModule(() =>
        {
            var newTop = Member("Top");
            var newParent = Member("Parent", "Top", newTop);
            var newLeft = Member("Left", "Parent", newParent);
            var newRight = Member("Right", "Parent", newParent);
            Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Left,Right", left, right));
            Assert.Throws<PyNotImplementedError>(() => Prepare("Bad", "Left,Right", newLeft, right));
            Member("Leaf", "Left,Right", newLeft, newRight);
        });
        InModule(() => Assert.Throws<PyNotImplementedError>(() => Prepare("Cross", "Left,Right", left, right)),
            PyTraceback.CreateCodeSource("other", "same.py", _ => "same"));
        object?[] frozen = [left, right];
        var leaf = Prepare("Leaf", "Left,Right", frozen);
        frozen[1] = other;
        PyOps.FinalizeOrdinaryClass(leaf);
        Assert.True(leaf.TryLookup("key", out var owner, out var value));
        Assert.Same(right, owner);
        Assert.Equal("right", value);
        Assert.Throws<PyNotImplementedError>(() => Prepare("Deep", "Leaf", leaf));
        Assert.Throws<PyNotImplementedError>(() => PyAbc.GuardNativeSequenceBases(new PyClass("Bad"), [parent]));
    });


    [Fact]
    public void IndependentRootsUseRealDistinctPublishedParents() => InModule(() =>
    {
        var a = Member("A");
        var b = Member("B");
        var c = Member("C");
        var derived = Member("Child", "A", a);
        b.SetAttr("pick", "from-b");
        c.SetAttr("pick", "from-c");
        var abc = Member("ABC", "@roots:A,B,C", a, b, c);
        var acb = Member("ACB", "@roots:A,C,B", a, c, b);
        Assert.True(abc.TryLookup("pick", out var origin, out var value));
        Assert.Same(b, origin);
        Assert.Equal("from-b", value);
        Assert.True(acb.TryLookup("pick", out origin, out value));
        Assert.Same(c, origin);
        Assert.Equal("from-c", value);
        Assert.Throws<PyNotImplementedError>(() => Prepare("Repeat", "@roots:A,B,B", a, b, b));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Forged", "@roots:A,B,C", a, c, b));
        Assert.Throws<PyNotImplementedError>(() => Prepare("NonRoot", "@roots:Child,B", derived, b));
        Assert.Throws<PyNotImplementedError>(() => Prepare("Short", "@roots:A", a));
    });

    [Theory]
    [InlineData("__bases__")]
    [InlineData("__base__")]
    [InlineData("__mro__")]
    [InlineData("__slots__")]
    [InlineData("__mro_entries__")]
    [InlineData("__init_subclass__")]
    [InlineData("__prepare__")]
    [InlineData("__new__")]
    [InlineData("__set_name__")]
    public void RealAncestorMutationRejectsBeforePreparingLeaf(string forged) => InModule(() =>
    {
        var parent = Member("Parent");
        var left = Member("Left", "Parent", parent);
        var right = Member("Right", "Parent", parent);
        parent.Attributes[forged] = PyNone.Instance;
        Assert.Throws<PyNotImplementedError>(() => Prepare("Leaf", "Left,Right", left, right));
    });

    [Fact]
    public void UnfinishedAndChangedLayoutAreRejected() => InModule(() =>
    {
        var parent = Prepare("Parent");
        Assert.Throws<PyNotImplementedError>(() => Prepare("Early", "Parent", parent));
        PyOps.FinalizeOrdinaryClass(parent);
        var left = Member("Left", "Parent", parent);
        var right = Member("Right", "Parent", parent);
        right.HasDictLayout = true;
        Assert.Throws<PyNotImplementedError>(() => Prepare("Leaf", "Left,Right", left, right));
    });
}

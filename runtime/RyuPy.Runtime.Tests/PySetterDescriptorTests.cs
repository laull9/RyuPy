// 只写描述符只复用普通类字典；声明时、消费时、变更后均须验证协议和存储身份。
using Xunit;
using static RyuPy.Runtime.Tests.PyRuntimeDataclassTests;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PySetterDescriptorTests
{
    private static PyClass Ordinary(string name, PyClass? parent = null, params (string, object?)[] attributes)
    {
        var cls = (PyClass)PyOps.MakeClass(name, parent is null ? [] : [parent], null);
        foreach (var (key, value) in attributes) cls.SetAttr(key, value);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    private static PyInstance Setter(Func<object?[], object?> body)
    {
        var root = Ordinary("Base", null, ("__set__", Fn("__set__", ["self", "obj", "value"], body)));
        return new PyInstance(Ordinary("Child", root));
    }

    private static PyClass Lexical(PyInstance descriptor)
    {
        object frame = PyLexicalClassFactory.Prepare("Owner", "Owner", "fixture", []);
        PyLexicalClassFactory.NamespaceSet(frame, "price", descriptor);
        return (PyClass)PyLexicalClassFactory.Finish(frame);
    }

    private static PyDict Dict(object? obj) => Assert.IsType<PyDict>(PyObject.GetAttr(obj, "__dict__"));

    [Fact]
    public void RealReceiverAndSetterOwnerObserveMutableDictionaryWithNoImplicitStore()
    {
        List<object?[]> calls = [];
        var descriptor = Setter(args =>
        {
            calls.Add(args);
            Dict(args[1]).Set("saved", args[2]);
            return 19L;
        });
        var parent = Lexical(descriptor);
        var child = Ordinary("Child", parent);
        var item = new PyInstance(child);
        PyObject.SetAttr(descriptor, "__set__", PyNone.Instance);
        PyPic.SetAttr(768, item, "price", 7L);
        Assert.Same(descriptor, PyPic.GetAttr(769, item, "price"));
        Assert.Same(descriptor, PyObject.GetAttr(new PySuper(child, item), "price"));
        Assert.Same(descriptor, Assert.Single(calls)[0]);
        Assert.Same(item, calls[0][1]);
        Assert.Equal(7L, PyObject.GetAttr(item, "saved"));
        PyDict old = Dict(item);
        old.Set("price", PyNone.Instance);
        PyPic.SetAttr(768, item, "price", 99L);
        Assert.Same(PyNone.Instance, PyPic.GetAttr(769, item, "price"));
        Assert.Equal("__delete__", Assert.Throws<PyAttributeError>(() => PyObject.DelAttr(item, "price")).PyMessage);
        Assert.True(old.Contains("price"));
        PyObject.DelAttr(item, "__dict__");
        Assert.NotSame(old, Dict(item));
        Assert.Same(descriptor, PyPic.GetAttr(769, item, "price"));
        PyObject.SetAttr(item, "__dict__", old);
        Assert.Same(old, Dict(item));
        Assert.Equal(99L, PyObject.GetAttr(item, "saved"));
        Assert.Throws<PyTypeError>(() => PyObject.SetAttr(item, "__dict__", 0L));
        Assert.Same(old, Dict(item));
        Assert.Equal(2, calls.Count);
    }

    [Fact]
    public void EmptySlotsDoNotGrowDictionaryAndOnlyNonSlottedDescendantHasOne()
    {
        var descriptor = Setter(args => { Dict(args[1]).Set("price", args[2]); return null; });
        var root = Ordinary("NoDict", null, ("__slots__", new PyTuple([])), ("price", descriptor));
        var item = new PyInstance(root);
        Assert.Throws<PyAttributeError>(() => Dict(item));
        Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(item, "price", 1L));
        var child = new PyInstance(Ordinary("Child", root));
        PyObject.SetAttr(child, "price", 2L);
        Assert.Equal(2L, PyObject.GetAttr(child, "price"));
        Assert.Throws<PyAttributeError>(() => Dict(item));
    }

    [Theory]
    [InlineData("__get__")]
    [InlineData("__delete__")]
    [InlineData("__set_name__")]
    [InlineData("__set__")]
    public void MixedOrReboundProtocolsFailBeforeCallbacksAndRecover(string name)
    {
        int writes = 0;
        var descriptor = Setter(args => { writes++; Dict(args[1]).Set("price", args[2]); return 9L; });
        var item = new PyInstance(Ordinary("Legacy", null, ("price", descriptor)));
        PyPic.SetAttr(770, item, "price", 3L);
        Assert.Equal(3L, PyPic.GetAttr(771, item, "price"));
        descriptor.Class.SetAttr(name, PyNone.Instance);
        Assert.Throws<PyNotImplementedError>(() => Lexical(descriptor));
        Assert.Throws<PyNotImplementedError>(() => PyPic.SetAttr(770, item, "price", 5L));
        Assert.Throws<PyNotImplementedError>(() => PyPic.GetAttr(771, item, "price"));
        Assert.Equal(1, writes);
        Assert.True(descriptor.Class.DeleteAttr(name));
        Assert.Equal(3L, PyPic.GetAttr(771, item, "price"));
        PyPic.SetAttr(770, item, "price", 11L);
        Assert.Equal(2, writes);
    }

    [Fact]
    public void FailureKeepsUserSideEffectsButNeverFabricatesAField()
    {
        var stop = new PyValueError("stop");
        var descriptor = Setter(args =>
        {
            Dict(args[1]).Set("marker", args[2]);
            throw stop;
        });
        var item = new PyInstance(Lexical(descriptor));
        Assert.Same(stop, Assert.Throws<PyValueError>(() => PyObject.SetAttr(item, "price", 5L)));
        Assert.Equal(5L, PyObject.GetAttr(item, "marker"));
        Assert.Same(descriptor, PyObject.GetAttr(item, "price"));
        Assert.False(Dict(item).Contains("price"));
    }

    [Fact]
    public void C3SelectsActualOwnerAndSetterAfterClassAndProtocolMutation()
    {
        var first = Setter(_ => throw new Exception("shadowed setter"));
        var selected = Setter(args => { Dict(args[1]).Set("memo", args[2]); return null; });
        var root = Ordinary("Root", null, ("memo", first));
        var left = Ordinary("Left", root);
        var right = Ordinary("Right", root, ("memo", selected));
        var leaf = (PyClass)PyOps.PrepareOrdinaryMiClass("Leaf", [left, right]);
        PyOps.FinalizeOrdinaryClass(leaf);
        var item = new PyInstance(leaf);
        Assert.Same(selected, PyObject.GetAttr(item, "memo"));
        PyPic.SetAttr(773, item, "memo", 43L);
        Assert.Equal(43L, PyPic.GetAttr(774, item, "memo"));
        selected.Class.SetAttr("__set__", Fn("__set__", ["self", "obj", "value"], args =>
        {
            Dict(args[1]).Set("other", args[2]);
            return null;
        }));
        PyPic.SetAttr(773, item, "memo", 44L);
        Assert.Equal(43L, PyPic.GetAttr(774, item, "memo"));
        Assert.Equal(44L, PyObject.GetAttr(item, "other"));
        left.SetAttr("memo", 0L);
        PyPic.SetAttr(773, item, "memo", 45L);
        Assert.Equal(45L, PyPic.GetAttr(774, item, "memo"));
        Assert.True(left.DeleteAttr("memo"));
        PyPic.SetAttr(773, item, "memo", 46L);
        Assert.Equal(45L, PyPic.GetAttr(774, item, "memo"));
        Assert.Equal(46L, PyObject.GetAttr(item, "other"));
    }

    [Fact]
    public void LateSetterCannotSwitchPreviouslyAllocatedStorageOrGrantForeignLayout()
    {
        var plain = Ordinary("Plain");
        Assert.False(plain.HasSlotLayout);
        var frame = PyLexicalClassFactory.Prepare("Child", "Child", "fixture", [plain]);
        var child = new PyInstance((PyClass)PyLexicalClassFactory.Finish(frame));
        PyPic.SetAttr(772, child, "price", 5L);
        var descriptor = Setter(_ => throw new Exception("not called"));
        Assert.Throws<PyNotImplementedError>(() => plain.SetAttr("price", descriptor));
        Assert.False(plain.Attributes.ContainsKey("price"));
        Assert.Throws<PyNotImplementedError>(() => child.Class.SetAttr("price", descriptor));
        Assert.Equal(5L, PyObject.GetAttr(child, "price"));
        Assert.Throws<PyNotImplementedError>(() => PyLexicalClassFactory.ValidateFamily(Lexical(descriptor), allowSetter: false));
    }
}

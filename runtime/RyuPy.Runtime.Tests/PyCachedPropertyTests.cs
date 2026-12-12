// 原生 cached_property 的冷命名、真实字典缓存及旧布局隔离。
using Xunit;
using static RyuPy.Runtime.Tests.PyFunctoolsTests;

namespace RyuPy.Runtime.Tests;

public class PyCachedPropertyTests
{
    private static PyCachedProperty New(PyFunction f) =>
        Assert.IsType<PyCachedProperty>(Invoke(Module["cached_property"], [], ["func"], [f]));

    [Fact]
    public void OnlyFinalOwnBindingsAreNamedAndPostAssignmentDoesNotBind()
    {
        var f = Function("f", (_, _, _, _) => 7L);
        var replaced = New(f);
        var plain = new PyClass("Plain");
        plain.SetAttr("x", replaced);
        plain.SetAttr("x", 42L);
        PyOps.FinalizeOrdinaryClass(plain);
        Assert.False(plain.HasSlotLayout);
        plain.SetAttr("late", replaced);
        Assert.Same(PyNone.Instance, replaced.GetAttr("attrname"));
        Assert.Throws<PyTypeError>(() => PyObject.GetAttr(new PyInstance(plain), "late"));
        var duplicate = new PyClass("Duplicate");
        duplicate.SetAttr("a", replaced);
        duplicate.SetAttr("b", replaced);
        Assert.Throws<PyTypeError>(() => PyOps.FinalizeOrdinaryClass(duplicate));
        Assert.Equal("a", replaced.GetAttr("attrname"));
    }

    [Fact]
    public void LexicalClassAndSuperUseOneLiveDictionaryWithoutRelaxingOtherDescriptors()
    {
        int calls = 0;
        var f = Function("f", (_, _, _, _) => (long)++calls);
        var root = PyLexicalClassFactory.Prepare("Root", "Root", "fixture", []);
        PyLexicalClassFactory.NamespaceSet(root, "value", New(f));
        var cls = Assert.IsType<PyClass>(PyLexicalClassFactory.Finish(root));
        var frame = PyLexicalClassFactory.Prepare("Child", "Child", "fixture", [cls]);
        var child = Assert.IsType<PyClass>(PyLexicalClassFactory.Finish(frame));
        var instance = new PyInstance(child);
        var dict = Assert.IsType<PyDict>(PyObject.GetAttr(instance, "__dict__"));
        var parent = new PySuper(child, instance);
        Assert.Equal(1L, PyObject.GetAttr(parent, "value"));
        Assert.Equal(1L, PyPic.GetAttr(71, instance, "value"));
        dict.Set("value", 20L);
        Assert.Equal(20L, PyObject.GetAttr(parent, "value"));
        PyObject.DelAttr(instance, "value");
        Assert.Equal(2L, PyPic.GetAttr(71, instance, "value"));
        Assert.Equal(2, calls);
        var unsupported = PyLexicalClassFactory.Prepare("Other", "Other", "fixture", []);
        PyLexicalClassFactory.NamespaceSet(unsupported, "x", Invoke(Module["lru_cache"], [f]));
        Assert.Throws<PyNotImplementedError>(() => PyLexicalClassFactory.Finish(unsupported));
    }
}

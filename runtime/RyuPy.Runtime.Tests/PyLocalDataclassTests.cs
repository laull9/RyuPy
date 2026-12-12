using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyLocalDataclassTests
{
    private static PyClass Make(string qualname = "make.<locals>.Item", object?[]? bases = null)
    {
        object frame = PyLexicalClassFactory.Prepare("Item", qualname, "source", bases ?? []);
        var annotations = new PyDict();
        annotations.Set("value", PyType.Get("int"));
        PyLexicalClassFactory.NamespaceSet(frame, "__annotations__", annotations);
        // 即使类体把限定名改成本地形式，也不能把非函数作用域伪装成支持域。
        PyLexicalClassFactory.NamespaceSet(frame, "__qualname__", "make.<locals>.Item");
        return (PyClass)PyLexicalClassFactory.Finish(frame);
    }

    [Fact]
    public void LeafCanGrowInstanceStorageButNotBecomeABaseOrChangeItsClass()
    {
        PyClass cls = Make();
        Assert.Same(cls, PyOps.ApplyDataclass(cls, false));
        var value = Assert.IsType<PyInstance>(cls.Invoke([1L], [], []));
        PyObject.SetAttr(value, "extra", 2L);
        Assert.Equal(2L, PyObject.GetAttr(value, "extra"));
        Assert.Throws<PyNotImplementedError>(() => cls.SetAttr("__init__", PyNone.Instance));
        Assert.Throws<PyNotImplementedError>(() => cls.DeleteAttr("__repr__"));
        Assert.Throws<PyNotImplementedError>(() => PyOps.ApplyDataclass(cls, false));
        Assert.Throws<PyNotImplementedError>(() => PyLexicalClassFactory.Prepare("D", "D", "source", [cls]));
        var child = (PyClass)PyOps.MakeClass("D", [cls], null);
        Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(child));
        Assert.Throws<PyNotImplementedError>(() => child.Invoke([], [], []));
        Assert.IsType<PyInstance>(cls.Invoke([3L], [], []));
    }

    [Fact]
    public void ForgedOriginExplicitBaseAndLateWritesCannotQualify()
    {
        PyClass changed = Make();
        changed.SetAttr("value", 3L);
        foreach (var cls in new[] { Make("Item"), Make(bases: [PyBaseObject.Type]), changed })
        {
            PyOps.ApplyDataclass(cls, false);
            Assert.Throws<PyNotImplementedError>(() => cls.Invoke([1L], [], []));
        }
    }
}

using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPlainDataclassChildTests
{
    private static PyClass Root(bool frozen = false, bool hooks = false)
    {
        var root = new PyClass("Measurement");
        PyOps.DeclareDataclass(root, ["ticks"], frozen);
        if (hooks) root.SetAttr("__post_init__", PyNativeFunctions.Create("__post_init__", ["self"], [null], 1, _ => PyNone.Instance));
        PyOps.FinalizeOrdinaryClass(root);
        return (PyClass)PyOps.ApplyDataclass(root, frozen);
    }

    [Fact]
    public void InheritedFieldsHaveRealRootIdentityAndChildStorage()
    {
        var root = Root();
        Assert.Same(root, PyRuntimeBases.Validate(root));
        var child = (PyClass)PyOps.PrepareRuntimeDerivedClass("Reading", [root]);
        PyOps.FinalizeOrdinaryClass(child);
        PyOps.DeclareDataclass(child, ["unit"], false);
        var item = Assert.IsType<PyInstance>(child.Invoke([], ["ticks"], [9L]));
        Assert.Same(child, item.Class);
        Assert.Equal(9L, PyObject.GetAttr(item, "ticks"));
        Assert.Same(root.Attributes["__dataclass_fields__"], PyObject.GetAttr(child, "__dataclass_fields__"));
        Assert.False(child.Attributes.ContainsKey("__init__"));
        Assert.False(child.Attributes.ContainsKey("__dataclass_fields__"));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(child));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root, allowDataclass: false));
    }

    [Fact]
    public void RejectsFrozenHookedAndReboundBaseBeforePublishingChild()
    {
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(Root(true)));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(Root(hooks: true)));
        var root = Root();
        object? original = root.Attributes["__init__"];
        root.SetAttr("__init__", PyNativeFunctions.Create("__init__", ["self"], [null], 1, _ => PyNone.Instance));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root));
        root.SetAttr("__init__", original);
        Assert.Same(root, PyRuntimeBases.Validate(root));
    }

    [Fact]
    public void GeneratedInitIdentityDoesNotGrantFastSlotsToImpureFactories()
    {
        var root = new PyClass("Batch");
        int calls = 0;
        var make = PyNativeFunctions.Create("make", [], [], 0, _ => { calls++; return new PyList(); });
        var field = PyOps.CallValue(PyDataclasses.CreateAttributes()["field"], [], ["default_factory"], [make]);
        root.SetAttr("items", field);
        PyOps.DeclareDataclass(root, ["items"], false);
        PyOps.FinalizeOrdinaryClass(root);
        PyOps.ApplyDataclass(root, false);
        Assert.Same(root, PyRuntimeBases.Validate(root));
        var cls = (PyClass)PyOps.PrepareRuntimeDerivedClass("Serial", [root]);
        PyOps.FinalizeOrdinaryClass(cls);
        var a = cls.Invoke([], [], []);
        var b = cls.Invoke([], [], []);
        Assert.NotSame(PyObject.GetAttr(a, "items"), PyObject.GetAttr(b, "items"));
        Assert.Equal(2, calls);
        var shared = new PyList();
        Assert.Same(shared, PyObject.GetAttr(cls.Invoke([shared], [], []), "items"));
        Assert.Same(shared, PyObject.GetAttr(root.Invoke([shared], [], []), "items"));
        Assert.Equal(2, calls);
    }

    [Theory]
    [InlineData("__slots__")]
    [InlineData("__init_subclass__")]
    [InlineData("__getattr__")]
    [InlineData("__dataclass_fields__")]
    public void NoNewLayoutOrMetaclassHooks(string name)
    {
        var root = Root();
        var child = (PyClass)PyOps.PrepareRuntimeDerivedClass("Bad", [root]);
        child.SetAttr(name, PyNone.Instance);
        Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(child));
        Assert.False(child.DataclassActive);
        Assert.Equal(8L, PyObject.GetAttr(root.Invoke([8L], [], []), "ticks"));
    }
}

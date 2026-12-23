// 仅测试既有普通表达式基类入口；动态、词法、再次装饰仍应单独拒绝。
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PySlotDataclassChildTests
{
    private static PyClass Root(bool frozen = false)
    {
        var source = new PyClass("Root");
        var fields = new PyDict();
        fields.Set("x", PyType.Get("int"));
        source.SetAttr("__annotations__", fields);
        PyOps.FinalizeOrdinaryClass(source);
        return Assert.IsType<PyClass>(PyOps.CallValue(PyDataclasses.CreateAttributes()["dataclass"],
            [source], ["slots", "frozen"], [true, frozen]));
    }

    private static PyClass Child(PyClass root)
    {
        var child = (PyClass)PyOps.MakeClass("Leaf", [root], null);
        PyOps.FinalizeOrdinaryClass(child);
        return child;
    }

    [Fact]
    public void MetadataAndStorageAreInheritedWithoutCopyingParentNamespace()
    {
        var root = Root();
        root.SetAttr("__slots__", new PyTuple(["not_a_field"]));
        var cls = Child(root);
        Assert.False(cls.Attributes.ContainsKey("__dataclass_fields__"));
        Assert.False(cls.Attributes.ContainsKey("__slots__"));
        Assert.Same(root.Attributes["__dataclass_fields__"], PyObject.GetAttr(cls, "__dataclass_fields__"));
        var instance = cls.Invoke([3L], [], []);
        var dictionary = Assert.IsType<PyDict>(PyObject.GetAttr(instance, "__dict__"));
        dictionary.Set("x", 15L);
        var slot = Assert.IsType<PyInstanceSlotDescriptor>(root.Attributes["x"]);
        Assert.Equal(3L, PyPic.GetAttr(101, instance, "x"));
        root.SetAttr("x", 11L);
        Assert.Equal(15L, PyPic.GetAttr(101, instance, "x"));
        root.SetAttr("x", slot);
        Assert.Equal(3L, PyPic.GetAttr(101, instance, "x"));
        Assert.Throws<PyTypeError>(() => PyHash.Of(instance));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(PyCopy.CreateAttributes()["copy"], [instance], [], []));
    }

    [Fact]
    public void NativeFamilyGuardsAndFrozenMetadataRemainAuthoritative()
    {
        var root = Root(true);
        var child = Child(root);
        PyOps.DeclareDataclass(child, ["extra"], false);
        var instance = child.Invoke([9L], [], []);
        Assert.Throws<PyFrozenInstanceError>(() => PyObject.SetAttr(instance, "x", 0L));
        Assert.Throws<PyTypeError>(() => PyObject.SetAttr(instance, "extra", 0L));
        Assert.Throws<PyNotImplementedError>(() => Child(child));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(child));
        Assert.Throws<PyNotImplementedError>(() => PyLexicalClassFactory.Prepare("Other", "Other", "test", [child]));
        Assert.Throws<PyNotImplementedError>(() => PyOps.ApplyDataclass(child, false));
    }

    [Theory]
    [InlineData("__setattr__")]
    [InlineData("__delattr__")]
    [InlineData("__getattribute__")]
    [InlineData("__init_subclass__")]
    [InlineData("__dataclass_fields__")]
    public void LateHookCannotSilentlyChangeLayout(string name)
    {
        var root = Root();
        var child = Child(root);
        foreach (var cls in new[] { root, child })
        {
            long version = cls.Version;
            Assert.Throws<PyNotImplementedError>(() => cls.SetAttr(name, PyNone.Instance));
            Assert.Equal(version, cls.Version);
        }
    }
}

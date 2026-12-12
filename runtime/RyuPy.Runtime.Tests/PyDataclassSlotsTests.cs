// 真实替代类型和拒绝域：原类与新类既共享生成函数，又绝不能共享实例布局。
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyDataclassSlotsTests
{
    private static object Apply(PyClass cls, params string[] options)
    {
        string[] names = ["slots", .. options];
        object?[] values = Array.ConvertAll(names, _ => (object?)true);
        return PyOps.CallValue(PyDataclasses.CreateAttributes()["dataclass"], [cls], names, values)!;
    }

    [Fact]
    public void ActualReplacementPreservesMetadataAndRejectsCrossOwnerAccess()
    {
        var cls = new PyClass("Label");
        var annotations = new PyDict();
        annotations.Set("tag", PyType.Get("str"));
        cls.SetAttr("__annotations__", annotations);
        cls.SetAttr("tag", "default");
        PyOps.FinalizeOrdinaryClass(cls);
        var result = Assert.IsType<PyClass>(Apply(cls, "kw_only"));
        Assert.NotSame(cls, result);
        Assert.False(result.IsSubclassOf(cls));
        Assert.Same(cls.Attributes["__init__"], result.Attributes["__init__"]);
        Assert.Same(cls.Attributes["__dataclass_fields__"], result.Attributes["__dataclass_fields__"]);
        Assert.True(cls.DataclassActive);
        Assert.False(cls.HasSlotLayout);
        Assert.False(result.HasInstanceDictionary);
        Assert.Throws<PyTypeError>(() => result.Invoke(["bad"], [], []));
        Assert.Throws<PyTypeError>(() => cls.Invoke(["bad"], [], []));
        var original = cls.Invoke([], [], []);
        var instance = result.Invoke([], [], []);
        var slot = Assert.IsType<PyInstanceSlotDescriptor>(result.Attributes["tag"]);
        Assert.Throws<PyTypeError>(() => slot.Read(original));
        Assert.Equal("default", slot.Read(instance));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(instance, "__dict__"));
        Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(instance, "extra", true));
        PyObject.DelAttr(instance, "tag");
        Assert.Throws<PyAttributeError>(() => slot.Read(instance));
    }

    [Theory]
    [InlineData("user_method")]
    [InlineData("__new__")]
    [InlineData("__init_subclass__")]
    [InlineData("__setattr__")]
    [InlineData("__delattr__")]
    public void UnsupportedHooksFailBeforeDecorating(string hook)
    {
        var cls = new PyClass("Hooks");
        PyOps.FinalizeOrdinaryClass(cls);
        cls.SetAttr(hook, PyNativeFunctions.Create("hook", [], [], 0, _ => throw new Exception("not reached")));
        Assert.Throws<PyNotImplementedError>(() => Apply(cls));
        Assert.False(cls.DataclassActive);
        Assert.False(cls.Attributes.ContainsKey("__dataclass_fields__"));
    }

    [Fact]
    public void LegacyFalsySlotsKeepsTheOriginalClassAndPreviousOptionBoundary()
    {
        var cls = new PyClass("Legacy");
        PyOps.FinalizeOrdinaryClass(cls);
        object? decorator = PyDataclasses.CreateAttributes()["dataclass"];
        Assert.Same(cls, PyOps.CallValue(decorator, [cls], ["slots"], [0L]));
        Assert.True(cls.DataclassActive);
        Assert.False(cls.HasSlotLayout);
        var next = new PyClass("Other");
        PyOps.FinalizeOrdinaryClass(next);
        var denied = Assert.Throws<PyNotImplementedError>(
            () => PyOps.CallValue(decorator, [next], ["slots"], [1L]));
        Assert.Equal("dataclass currently supports only the frozen option", denied.Message);
        Assert.False(next.DataclassActive);
    }

    [Fact]
    public void ExistingSlotsAndOrdinaryInheritanceAreNotSilentlyFlattened()
    {
        var cls = new PyClass("Base");
        cls.SetAttr("__slots__", new PyTuple([]));
        PyOps.FinalizeOrdinaryClass(cls);
        Assert.Throws<PyTypeError>(() => Apply(cls));
        var child = new PyClass("Child") { BaseClass = cls };
        PyOps.FinalizeOrdinaryClass(child);
        Assert.Throws<PyNotImplementedError>(() => Apply(child));
    }
}

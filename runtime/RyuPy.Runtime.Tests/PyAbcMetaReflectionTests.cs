// 既有ABC的canonical元类反射与原权限隔离；不用类名/公开模块字典授予元类或继承关系。
using System.Linq;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyAbcMetaReflectionTests
{
    private static PyNativeType Meta => PyAbc.Metaclass;
    private static PyClass Root(string name) => (PyClass)PyAbc.CreateAttributes()[name]!;
    private static object? Check(string name, object? x, object? y) => PyOps.CallBuiltin(name, [x, y], [], []);

    [Fact]
    public void ExistingRootsAndPhysicalMetaclassIdentity()
    {
        var exports = PyAbc.CreateMetaAttributes();
        Assert.Same(Meta, exports["ABCMeta"]);
        Assert.Same(PyAbc.ContextRoot.BaseClass, exports["ABC"]);
        Assert.Same(PyType.Get("type"), PyObject.TypeOf(Meta));
        Assert.Same(PyType.Get("type"), PyObject.GetAttr(Meta, "__class__"));
        Assert.Same(PyType.Get("type"), PyObject.GetAttr(Meta, "__base__"));
        Assert.Equal(new object?[] { Meta, PyType.Get("type"), PyBaseObject.Type },
            Assert.IsType<PyTuple>(PyObject.GetAttr(Meta, "__mro__")).Items);
        Assert.Equal(true, Check("issubclass", Meta, PyType.Get("type")));
        Assert.Equal(true, Check("issubclass", Meta, Meta));
        Assert.Equal(false, Check("issubclass", PyType.Get("type"), Meta));
        Assert.Equal(false, Check("isinstance", Meta, Meta));
        Assert.Equal(true, Check("isinstance", Meta, PyType.Get("type")));
        string[] names = ["Iterable", "Iterator", "Generator", "Sized", "Container", "Collection", "Sequence",
            "MutableSequence", "Mapping", "MutableMapping", "Set", "MutableSet", "Callable", "Reversible",
            "MappingView", "KeysView", "ItemsView", "ValuesView"];
        // Hashable是真实独立出口；既有十八个规范根的签发集合不随出口增加扩张。
        var roots = PyAbc.CreateAttributes();
        Assert.Equal(names.Order(), roots.Where(pair => pair.Value is PyClass root && PyAbc.IsAbc(root)).Select(pair => pair.Key).Order());
        Assert.Equal(names.Append("Hashable").Order(), roots.Keys.Order());
        var hashable = Assert.IsType<PyClass>(roots["Hashable"]);
        Assert.Same(hashable, PyAbc.CreateAttributes()["Hashable"]);
        Assert.True(PyAbc.IsHashableRoot(hashable));
        Assert.False(PyAbc.IsAbc(hashable));
        Assert.False(PyAbc.HasCanonicalMetaclass(hashable));
        Assert.Throws<PyNotImplementedError>(() => PyObject.TypeOf(hashable));
        Assert.Throws<PyNotImplementedError>(() => Check("isinstance", hashable, Meta));
        Assert.Equal(false, Check("issubclass", hashable, Meta));
        Assert.Throws<PyNotImplementedError>(() => Check("isinstance", Meta, hashable));
        Assert.Throws<PyNotImplementedError>(() => Check("isinstance", PyAbc.RootType("Sequence"), hashable));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(hashable, "__dict__"));
        foreach (var cls in names.Select(PyAbc.RootType)
            .Concat(new[] { PyAbc.ContextRoot, PyAbc.ContextRoot.BaseClass! }))
        {
            Assert.Same(Meta, PyObject.TypeOf(cls));
            Assert.Same(Meta, PyObject.GetAttr(cls, "__class__"));
            Assert.Equal(true, Check("isinstance", cls, Meta));
            Assert.Equal(false, Check("issubclass", cls, Meta));
        }
        Assert.False(PyAbc.IsAbc(PyAbc.ContextRoot.BaseClass!));
        Assert.False(PyAbc.IsAbc(PyAbc.ContextRoot));
        Assert.False(PyAbc.IsAbc(Meta));
        Assert.NotSame(Meta, PyNativeType.LookupByName("ABCMeta"));
    }

    [Fact]
    public void ExistingVirtualMembershipAndUserHomonymsDoNotChangeMetaclass()
    {
        var ordinary = new PyClass("ABCMeta");
        ordinary.SetAttr("__module__", "abc");
        ordinary.FinalizeOrdinaryConstruction();
        var mapping = Root("Mapping");
        Assert.Same(PyType.Get("type"), PyObject.TypeOf(ordinary));
        Assert.Equal(false, Check("isinstance", ordinary, Meta));
        Assert.Same(ordinary, PyOps.CallValue(PyObject.GetAttr(mapping, "register"), [ordinary], [], []));
        Assert.Equal(true, Check("issubclass", ordinary, mapping));
        Assert.Equal(false, Check("issubclass", ordinary, Meta));
        Assert.Equal(false, Check("isinstance", ordinary, Meta));
        Assert.Same(PyType.Get("type"), PyObject.TypeOf(ordinary));
        Assert.DoesNotContain(mapping, ordinary.MroTuple().Items);
        var proxy = new PyClass("Proxy");
        proxy.SetAttr("__class__", Meta);
        proxy.FinalizeOrdinaryConstruction();
        Assert.Throws<PyNotImplementedError>(() => Check("isinstance", new PyInstance(proxy), Meta));
        Assert.Throws<PyTypeError>(() => Check("issubclass", 1L, Meta));
    }

    [Fact]
    public void NoNewMetaclassConstructionOrRegistration()
    {
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(Meta, ["Made", new PyTuple([PyBaseObject.Type]), new PyDict()], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(Meta));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(Meta, "__dict__"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(Meta, "register"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(Meta, "extra", 1L));
        Assert.Throws<PyNotImplementedError>(() => PyObject.DelAttr(Meta, "extra"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(Root("Iterable"), "register"));
        Assert.False(PyAbc.CreateMetaAttributes().ContainsKey("abstractmethod"));
    }
}

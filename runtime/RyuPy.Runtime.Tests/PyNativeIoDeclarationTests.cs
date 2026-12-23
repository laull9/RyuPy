using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyNativeIoDeclarationTests
{
    [Fact]
    public void ActualNativeRootSeparatePhysicalAndVirtualAncestors()
    {
        PyNativeModules.Register();
        var root = (PyNativeType)PyModules.ImportAttr("io", "TextIOWrapper")!;
        var abc = (PyNativeType)PyModules.ImportAttr("io", "TextIOBase")!;
        var physical = (PyNativeType)root.GetAttr("__base__")!;
        Assert.NotSame(abc, physical);
        Assert.Same(physical, ((PyTuple)root.GetAttr("__bases__")!).Items[0]);
        var mro = (PyTuple)root.GetAttr("__mro__")!;
        Assert.Same(mro, root.GetAttr("__mro__"));
        Assert.Equal(4, mro.Length);
        Assert.Same(physical, mro.Items[1]);
        Assert.Same(PyBaseObject.Type, mro.Items[3]);
        var method = Assert.IsType<PyBuiltinMethod>(root.GetAttr("mro"));
        var another = Assert.IsType<PyBuiltinMethod>(root.GetAttr("mro"));
        Assert.NotSame(method, another);
        Assert.True(method.SameMethod(another));
        Assert.Same(root, method.GetMetadata("__self__"));
        Assert.Equal("TextIOWrapper.mro", method.GetMetadata("__qualname__"));
        Assert.Same(PyType.Get("builtin_function_or_method"), method.GetMetadata("__class__"));
        var list = Assert.IsType<PyList>(PyOps.CallValue(method, [], [], []));
        Assert.NotSame(list, PyOps.CallValue(method, [], [], []));
        Assert.Same(physical, list.Items[1]);
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [1L], [], []));
        Assert.True(root.IsSubclassOf(abc));
        Assert.False(physical.IsSubclassOf(abc));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [PyBaseObject.Type, root], [], []));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [PyBaseObject.Type, physical], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root));
        Assert.Same(root, PyRuntimeBases.ValidatePreparedSingleBase(root));
        Assert.Throws<PyNotImplementedError>(() => PyOps.MakeClass("Wrong", [root], null));
        Assert.Throws<PyNotImplementedError>(() => root.Invoke([], [], []));
    }

    [Fact]
    public void DeclaredClassesStayRealAndEveryAllocationPathRejects()
    {
        PyNativeModules.Register();
        var root = (PyNativeType)PyModules.ImportAttr("io", "TextIOWrapper")!;
        PyClass Make(string name, object parent)
        {
            var cls = (PyClass)PyOps.PrepareRuntimeDerivedClass(name, [PyRuntimeBases.ValidatePreparedSingleBase(parent)]);
            cls.SetAttr("label", name);
            PyOps.FinalizeOrdinaryClass(cls);
            return cls;
        }
        var parent = Make("Journal", root);
        var child = Make("Revision", parent);
        Assert.Same(root, PyObject.GetAttr(parent, "__base__"));
        Assert.Same(parent, PyObject.GetAttr(child, "__base__"));
        Assert.Same(child, child.MroTuple().Items[0]);
        Assert.Same(parent, child.MroTuple().Items[1]);
        Assert.Same(root, child.MroTuple().Items[2]);
        var childList = Assert.IsType<PyList>(PyOps.CallValue(PyObject.GetAttr(child, "mro"), [], [], []));
        Assert.Same(parent, childList.Items[1]);
        Assert.True(child.IsSubclassOf(parent));
        Assert.True(PyNativeTextDeclaration.IsSubclass(child, root));
        var fake = new PyClass("TextIOWrapper");
        PyOps.FinalizeOrdinaryClass(fake);
        Assert.Same(fake, PyRuntimeBases.ValidatePreparedSingleBase(fake));
        Assert.IsType<PyInstance>(fake.Invoke([], [], []));
        Assert.False(PyNativeTextDeclaration.IsDeclaration(fake));
        foreach (var cls in new[] {parent, child})
        {
            Assert.Throws<PyNotImplementedError>(() => cls.Invoke([], [], []));
            Assert.Throws<PyNotImplementedError>(() => new PyInstance(cls));
            Assert.Throws<PyNotImplementedError>(() => cls.AllocateFromObject(0, 0));
            Assert.Throws<PyNotImplementedError>(() => new PySuper(cls, cls));
            Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(cls, "write"));
            Assert.Throws<PyNotImplementedError>(() => cls.SetAttr("__bases__", PyNone.Instance));
            Assert.Throws<PyNotImplementedError>(() => cls.SetAttr("__class__", PyNone.Instance));
            Assert.Throws<PyNotImplementedError>(() => PyOps.PrepareOrdinaryMiClass("Invalid", [cls, fake]));
            Assert.Throws<PyNotImplementedError>(() => PyOps.ApplyDataclass(cls, false));
        }
    }

    [Fact]
    public void UnknownDescriptorFailsFinalizationAndCannotBecomeBase()
    {
        var root = PyNativeIoHierarchy.Wrapper;
        var cls = (PyClass)PyOps.PrepareRuntimeDerivedClass("Bad", [root]);
        var descriptor = new PyClass("Descriptor");
        PyOps.FinalizeOrdinaryClass(descriptor);
        cls.SetAttr("bad", new PyInstance(descriptor));
        Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(cls));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.ValidatePreparedSingleBase(cls));
        Assert.Throws<PyNotImplementedError>(() => cls.Invoke([], [], []));
    }
}

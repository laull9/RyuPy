// 只验真实 Mapping 的虚拟关系，不把它写回名义继承、类发布凭据或实例布局。
using System.Runtime.CompilerServices;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyAbcRegistrationTests
{
    private static PyClass Mapping => PyAbc.RootType("Mapping");
    private static object Register(object? value) => PyOps.CallValue(PyObject.GetAttr(Mapping, "register"), [value], [], [])!;
    private static bool Sub(object cls, PyClass root) =>
        Assert.IsType<bool>(PyOps.CallBuiltin("issubclass", [cls, root], [], []));
    private static bool Instance(object? value, PyClass root) =>
        Assert.IsType<bool>(PyOps.CallBuiltin("isinstance", [value, root], [], []));
    private static PyClass Ordinary(string name, PyClass? parent = null)
    {
        var cls = (PyClass)PyOps.MakeClass(name, parent is null ? [] : [parent], null);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void RegistrationIsIdempotentFollowsRealParentsAndNeverGrantsNominalAuthority()
    {
        var parent = Ordinary("Ledger");
        var child = Ordinary("Row", parent);
        var leaf = Ordinary("Audit", child);
        var item = new PyInstance(leaf);
        var token = PyAbc.RegistrationToken;
        Assert.False(Instance(item, Mapping));
        Assert.False(Sub(leaf, Mapping));
        Assert.Same(parent, Register(parent));
        Assert.Equal(token + 1, PyAbc.RegistrationToken);
        foreach (object cls in new object[] { parent, child, leaf, Mapping, PyAbc.RootType("MutableMapping"), PyType.Get("dict") })
            Assert.Same(cls, Register(cls));
        Assert.Equal(token + 1, PyAbc.RegistrationToken);
        foreach (string name in new[] { "Mapping", "Collection", "Sized", "Container", "Iterable" })
        {
            Assert.True(Sub(leaf, PyAbc.RootType(name)));
            Assert.True(Instance(item, PyAbc.RootType(name)));
        }
        Assert.False(Sub(leaf, PyAbc.RootType("MutableMapping")));
        Assert.False(Sub(leaf, PyAbc.RootType("Sequence")));
        Assert.False(Sub(Ordinary("Ledger"), Mapping));
        Assert.False(leaf.IsSubclassOf(Mapping));
        Assert.False(PyAbc.IsAbc(leaf));
        Assert.False(leaf.HasSlotLayout);
        Assert.DoesNotContain(Mapping, leaf.MroTuple().Items);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(item, "keys"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(item, "register"));
    }

    [Fact]
    public void RealAliasesCannotBeForgedAndRejectedCallsDoNotInvalidate()
    {
        var method = Assert.IsType<PyBoundMethod>(PyObject.GetAttr(Mapping, "register"));
        Assert.Same(Mapping, PyObject.GetAttr(method, "__self__"));
        Assert.Same(method.Target, PyObject.GetAttr(PyObject.GetAttr(Mapping, "register"), "__func__"));
        Assert.False(Mapping.Attributes.ContainsKey("register"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(Mapping, "unregister"));
        var fake = Ordinary("Mapping");
        var real = Ordinary("Record");
        var token = PyAbc.RegistrationToken;
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(fake, "register"));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(method.Target, [fake, real], [], []));
        Assert.Throws<PyNotImplementedError>(() => Register(new PyClass("Unfinished")));
        Assert.Throws<PyNotImplementedError>(() => Register(PyType.Get("int")));
        foreach (object candidate in new object[] { 1L, PyNone.Instance, new PyInstance(real) })
            Assert.Equal("Can only register classes", Assert.Throws<PyTypeError>(() => Register(candidate)).PyMessage);
        foreach (var ancestor in Mapping.MroTuple().Items.Skip(1))
            Assert.Equal("Refusing to create an inheritance cycle",
                Assert.Throws<PyRuntimeError>(() => Register(ancestor)).PyMessage);
        Assert.False(Sub(real, Mapping));
        Assert.Equal(token, PyAbc.RegistrationToken);
    }

    [Fact]
    public void OnlyTheActualSlottedReplacementAndItsRealChildrenParticipate()
    {
        var original = new PyClass("Row");
        var annotations = new PyDict();
        annotations.Set("n", PyType.Get("int"));
        original.SetAttr("__annotations__", annotations);
        PyOps.FinalizeOrdinaryClass(original);
        var replacement = Assert.IsType<PyClass>(PyOps.CallValue(PyDataclasses.CreateAttributes()["dataclass"],
            [original], ["slots"], [true]));
        var child = Ordinary("Child", replacement);
        Assert.Same(replacement, Register(replacement));
        Assert.False(Sub(original, Mapping));
        Assert.True(Sub(child, Mapping));
        Assert.True(Instance(child.Invoke([4L], [], []), Mapping));
        Assert.False(child.IsSubclassOf(Mapping));
        Assert.False(Instance(original.Invoke([5L], [], []), Mapping));
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (WeakReference Parent, WeakReference Child) TemporaryRegistration()
    {
        var parent = Ordinary("Transient");
        var child = Ordinary("Child", parent);
        Register(parent);
        Assert.True(Sub(child, Mapping));
        Assert.True(Instance(new PyInstance(child), Mapping));
        return (new(parent), new(child));
    }

    [Fact]
    public void RegistryDoesNotRetainRegisteredOrQueriedClasses()
    {
        var refs = TemporaryRegistration();
        long token = PyAbc.RegistrationToken;
        GC.Collect();
        GC.WaitForPendingFinalizers();
        GC.Collect();
        Assert.False(refs.Parent.IsAlive);
        Assert.False(refs.Child.IsAlive);
        Assert.Equal(token, PyAbc.RegistrationToken);
        Assert.True(Sub(PyType.Get("dict"), Mapping));
        Assert.True(Sub(PyMappingProxy.Type, Mapping));
        Assert.False(Sub(Ordinary("Transient"), Mapping));
    }
}

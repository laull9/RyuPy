// 真实slot关系、弱实际类与原有注册token；不把ABC当作实际hash键准入。
using System;
using System.Runtime.CompilerServices;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyHashableAbcTests
{
    private static PyClass Root => Assert.IsType<PyClass>(PyAbc.CreateAttributes()["Hashable"]);
    private static bool Sub(object? child) => Assert.IsType<bool>(PyOps.CallBuiltin("issubclass", [child, Root], [], []));
    private static bool Instance(object? value) => Assert.IsType<bool>(PyOps.CallBuiltin("isinstance", [value, Root], [], []));
    private static PyClass Ordinary(string name)
    {
        var cls = (PyClass)PyOps.MakeClass(name, [], null);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void RealRootIsAbstractButDoesNotAcquireOtherAbcCapabilities()
    {
        var root = Root;
        Assert.True(PyAbc.IsHashableRoot(root));
        Assert.False(PyAbc.IsAbc(root));
        Assert.False(root.IsCompletedOrdinaryLexicalBase);
        Assert.Same(PyBaseObject.Type, root.DirectBasesTuple().Items[0]);
        Assert.Equal(new[] { "__hash__" }, root.AbcAbstractNames);
        var body = PyObject.GetAttr(root, "__hash__");
        Assert.Equal(true, PyObject.GetAttr(body, "__isabstractmethod__"));
        Assert.Equal(0L, PyOps.CallValue(body, [PyNone.Instance], [], []));
        Assert.True(Sub(root));
        Assert.True(Sub(PyBaseObject.Type));
        Assert.True(Instance(root));
        Assert.Equal("Can't instantiate abstract class Hashable without an implementation for abstract method '__hash__'",
            Assert.Throws<PyTypeError>(() => root.Invoke([], [], [])).PyMessage);
        Assert.Equal("Hashable() takes no arguments",
            Assert.Throws<PyTypeError>(() => root.Invoke([1L], [], [])).PyMessage);
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root));
        Assert.Throws<PyNotImplementedError>(() => PyObject.TypeOf(root));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(root, "register"));
        Assert.Equal("Hashable class dictionary reflection is not supported",
            Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(root, "__dict__")).PyMessage);
        Assert.Throws<PyTypeError>(() => PyOps.GetItem(root, PyType.Get("int")));
        Assert.Throws<PyNotImplementedError>(() => root.SetAttr("__subclasshook__", PyNone.Instance));
        Assert.Throws<PyNotImplementedError>(() => root.DeleteAttr("__hash__"));
        var unrelated = Ordinary("Hashable");
        Assert.False(PyAbc.IsHashableRoot(unrelated));
        var snapshot = Assert.IsType<PyDict>(PyObject.GetAttr(unrelated, "__dict__"));
        snapshot.Set("probe", 42L);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(unrelated, "probe"));
        Assert.True(Sub(unrelated));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [PyType.Get("int"), unrelated], [], []));
    }

    [Fact]
    public void ActualSlotAndBuiltinTypeNotKeyComputation()
    {
        var tuple = new PyTuple([new PyList()]);
        Assert.True(Sub(PyType.Get("tuple")));
        Assert.True(Instance(tuple));
        Assert.Throws<PyTypeError>(() => PyHash.Of(tuple));
        Assert.False(Sub(PyType.Get("dict_keys")));
        Assert.True(Sub(PyType.Get("dict_values")));
        Assert.False(Sub(PyType.Get("dict_items")));
        Assert.True(Sub(PySlice.Type)); // 当前3.12语言版本。
        var cls = Ordinary("list");
        Assert.True(Sub(cls));
        var another = Ordinary("tuple");
        another.SetAttr("__hash__", PyNone.Instance);
        Assert.False(Sub(another));
        var noncallable = Ordinary("Bad");
        noncallable.SetAttr("__hash__", 7L);
        Assert.True(Instance(new PyInstance(noncallable)));
        Assert.Throws<PyTypeError>(() => PyHash.Of(new PyInstance(noncallable)));

        var classValue = Ordinary("MetaControl");
        Assert.True(Instance(classValue));
        classValue.SetAttr("__hash__", PyNone.Instance);
        Assert.False(Sub(classValue)); // 类对象查询不能提前暖实例类缓存。
    }

    [Fact]
    public void PositiveStaysNegativeOnlyFollowsRealRegistrationToken()
    {
        var a = Ordinary("Same");
        var b = Ordinary("Same");
        b.SetAttr("__hash__", PyNone.Instance);
        Assert.True(Sub(a));
        Assert.False(Sub(b));
        a.SetAttr("__hash__", PyNone.Instance);
        b.DeleteAttr("__hash__");
        Assert.True(Instance(new PyInstance(a)));
        Assert.False(Instance(new PyInstance(b)));
        long old = PyAbc.RegistrationToken;
        var mapping = PyAbc.RootType("Mapping");
        var unrelated = Ordinary("Registration");
        Assert.Same(unrelated, PyOps.CallValue(PyObject.GetAttr(mapping, "register"), [unrelated], [], []));
        Assert.Equal(old + 1, PyAbc.RegistrationToken);
        Assert.True(Sub(a));
        Assert.True(Sub(b));
        b.SetAttr("__hash__", PyNone.Instance);
        Assert.True(Sub(b));
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (WeakReference Positive, WeakReference Negative) TemporaryChecks()
    {
        var a = Ordinary("Transient");
        var b = Ordinary("Transient");
        b.SetAttr("__hash__", PyNone.Instance);
        Assert.True(Sub(a));
        Assert.False(Sub(b));
        return (new(a), new(b));
    }

    [Fact]
    public void CacheDoesNotRetainEitherActualClassIdentity()
    {
        var refs = TemporaryChecks();
        GC.Collect();
        GC.WaitForPendingFinalizers();
        GC.Collect();
        Assert.False(refs.Positive.IsAlive);
        Assert.False(refs.Negative.IsAlive);
        Assert.True(Sub(Ordinary("Transient")));
    }

    [Fact]
    public void ActualTupleDerivedCarriersAreNotCastToBuiltinType()
    {
        var point = PyNamedTupleFactory.Invoke(["Point", new PyList(["x"])], ["module"], ["subject"]);
        var value = Assert.IsType<PyNamedTupleInstance>(point.Invoke([1L], [], []));
        Assert.Same(point, PyObject.TypeOf(value));
        Assert.Throws<PyNotImplementedError>(() => Instance(value));
        Assert.Throws<PyNotImplementedError>(() => Sub(point));
        var url = Assert.IsType<PyUrlResult>(PyOps.CallValue(PyUrlParse.CreateAttributes()["urlparse"],
            ["https://example.test/path"], [], []));
        var urlType = Assert.IsType<PyNativeType>(PyObject.TypeOf(url));
        Assert.Throws<PyNotImplementedError>(() => Instance(url));
        Assert.Throws<PyNotImplementedError>(() => Sub(urlType));
        Assert.True(Instance(new PyTuple([new PyList()])));
    }

    private sealed class UnverifiedNative : PyNativeObject
    {
        public override string TypeName => throw new InvalidOperationException("unverified native type name must not be read");
        public override object? GetAttr(string name) => throw new InvalidOperationException(name);
    }

    [Fact]
    public void NativeAndUnfinishedClassAreNotInferredFromNamesOrHooks()
    {
        Assert.Throws<PyNotImplementedError>(() => Sub(new PyClass("tuple")));
        var native = PyNativeType.DefineUnregistered("tuple", "unrelated", (_, _, _) => null, _ => false);
        Assert.Throws<PyNotImplementedError>(() => Sub(native));
        Assert.Throws<PyNotImplementedError>(() => Instance(new UnverifiedNative()));
        var cls = new PyClass("Native") { NativeDefinitionModule = "unverified" };
        PyOps.FinalizeOrdinaryClass(cls);
        Assert.Throws<PyNotImplementedError>(() => Sub(cls));
        Assert.Throws<PyNotImplementedError>(() => Instance(new PyInstance(cls)));
    }
}

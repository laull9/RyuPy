#if NATIVE_TYPE_FACTORY
using Xunit;

namespace RyuPy.Runtime.Tests;

// 用正式代码来源、签名、模块帧和函数对象测冷 ABI。没有编译 Python 类语句。
[Collection("生成器帧栈")]
public sealed class PyOwnedTypeTests
{
    private static object Root => PyType.Get("type");
    private static object Origin() => PyTraceback.CreateLegacyCodeSourceV1("unit", "unit.py", _ => "unit");
    private static void Frame(object source, Action run)
    {
        long depth = PyTraceback.CaptureDepth();
        try
        {
            var module = PyTraceback.CreateModuleExecutionSourceWithCode(source, null);
            PyTraceback.PushFrameWithOrigin("unit.py", "<module>", module);
            run();
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    private static PyDict Namespace(bool product = true)
    {
        var ns = new PyDict();
        ns.Set("__module__", "unit");
        if (product) ns.Set("__slots__", new PyTuple([]));
        return ns;
    }

    private static PyFunction Method(object source, string name, PyCall body, bool super = false)
    {
        var sig = PySignature.Create(name, ["self"], ["pos"], ["0"]);
        PyFunctionDefinition.RegisterSource(sig, name, 1, source);
        return new PyFunction(name, sig, body, [], usesSuper: super);
    }

    private static PyClass Meta(object source, PyCall call, PyCall? init = null)
    {
        var ns = Namespace(false);
        ns.Set("__call__", Method(source, "__call__", call));
        if (init is not null) ns.Set("__init__", Method(source, "__init__", init));
        return PyClass.BuildOwnedType(Root, "M", new PyTuple([Root]), ns);
    }

    private static object? Call(object target, params object?[] args) => PyOps.CallValue(target, args, [], []);
    private static bool Is(object value, object type) => (bool)PyOps.CallBuiltin("isinstance", [value, type], [], [])!;
    private static bool Sub(object value, object type) => (bool)PyOps.CallBuiltin("issubclass", [value, type], [], [])!;
    private static PyTuple Tuple(PyClass cls, string field) => Assert.IsType<PyTuple>(PyObject.GetAttr(cls, field));
    private static PyDict Snapshot(object proxy) => Assert.IsType<PyDict>(PyObject.InvokeMethod(proxy, "copy", [], [], []));
    private static PyList Log(PyClass cls) => Assert.IsType<PyList>(PyObject.GetAttr(cls, "log"));

    private static object? Start(PyFunction fn, object?[] a, string[] names, object?[] values)
    {
        var cls = Assert.IsType<PyClass>(a[0]);
        Assert.Same(Tuple(cls, "__bases__"), a[2]);
        var ns = Assert.IsType<PyDict>(a[3]);
        Log(cls).Items.Add(ns);
        cls.SetAttr("memo", new PyDict());
        return PyNone.Instance;
    }

    private static object? Memo(PyFunction fn, object?[] a, string[] names, object?[] values)
    {
        var cls = Assert.IsType<PyClass>(a[0]);
        Log(cls).Items.Add("call");
        var memo = Assert.IsType<PyDict>(PyObject.GetAttr(cls, "memo"));
        if (memo.TryGet(a[1], out object? hit)) return hit;
        long depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin("unit.py", "__call__", fn);
            var result = PyClass.InvokeTypeCall(Root, cls, [], ["key"], [a[1]]);
            memo.Set(a[1], result);
            return result;
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    private static object? Record(PyFunction fn, object?[] a, string[] names, object?[] values)
    {
        var cls = Assert.IsType<PyInstance>(a[0]).Class;
        var key = names.Length == 0 ? a[1] : names is ["key"] ? values[0] : throw new PyTypeError("unexpected keyword");
        Log(cls).Items.Add($"{cls.Name}:{key}");
        return PyNone.Instance;
    }

    [Fact]
    public void NewIdentityOrderedLiveProxyAndExplicitDefaultCall()
    {
        var unit = Origin();
        Frame(unit, () =>
        {
            var m = Meta(unit, Memo, Start);
            var body = Namespace();
            var log = new PyList();
            log.Items.Add("body");
            body.Set("log", log);
            body.Set("__qualname__", "Original.Token");
            var method = Method(unit, "__init__", Record);
            body.Set("__init__", method);
            var old = PyClass.BuildOwnedType(Root, "Token", new PyTuple([PyBaseObject.Type]), body);
            var ns = Snapshot(PyObject.GetAttr(old, "__dict__")!);
            var cls = Assert.IsType<PyClass>(Call(m, old.Name, Tuple(old, "__bases__"), ns));
            Assert.NotSame(old, cls);
            Assert.False(Sub(cls, old));
            Assert.Same(method, PyObject.GetAttr(cls, "__init__"));
            Assert.Same(log, Log(cls));
            Assert.Same(Root, PyObject.TypeOf(old));
            Assert.Same(m, PyObject.TypeOf(cls));
            Assert.Same(Root, PyObject.TypeOf(m));
            Assert.True(Is(cls, m) && Is(cls, Root) && Sub(m, Root));
            Assert.False(Is(old, m) || Sub(cls, m) || Is(cls, new PyClass("PyClass")));
            Assert.Equal(new object?[] { m, Root, PyBaseObject.Type }, Tuple(m, "__mro__").Items);
            Assert.Same(Root, PyObject.GetAttr(m, "__base__"));
            Assert.Equal("Original.Token", PyObject.GetAttr(old, "__qualname__"));
            Assert.Equal("Token", PyObject.GetAttr(cls, "__qualname__"));
            var live = Assert.IsType<PyMappingProxy>(PyObject.GetAttr(cls, "__dict__"));
            Assert.Equal(new object?[] { "__module__", "__slots__", "log", "__init__", "__doc__", "memo" },
                Snapshot(live).Keys.ToArray());
            ns.Set("log", 5L);
            Assert.Same(log, Snapshot(live).Get("log"));
            cls.SetAttr("extra", 4L);
            var snapshot = Snapshot(live);
            Assert.True(cls.DeleteAttr("extra"));
            Assert.False(Snapshot(live).Contains("extra"));
            Assert.Equal(4L, snapshot.Get("extra"));
            var x = Assert.IsType<PyInstance>(Call(cls, 5L));
            Assert.Same(x, Call(cls, 5L));
            Assert.NotSame(x, PyClass.InvokeTypeCall(Root, cls, [5L], [], []));
            Assert.True(Is(x, cls) && !Is(x, old) && !Is(x, m));
            Assert.Equal(new object?[] { "body", ns, "call", "Token:5", "call", "Token:5" }, log.Items.ToArray());
        });
    }

    private static object? Select(PyFunction fn, object?[] a, string[] names, object?[] values) =>
        (long)a[1]! < 0 ? PyNone.Instance : PyClass.InvokeTypeCall(Root, a[0], [a[1]], names, values);

    private static object? InstanceCall(PyFunction fn, object?[] a, string[] names, object?[] values) => 42L;

    [Fact]
    public void InheritedProductSeparatesMetaclassFromInstanceCall()
    {
        var unit = Origin();
        Frame(unit, () =>
        {
            var other = Meta(unit, Select);
            var fields = Namespace();
            fields.Set("log", new PyList());
            fields.Set("__init__", Method(unit, "__init__", Record));
            fields.Set("__call__", Method(unit, "__call__", InstanceCall));
            var parent = Assert.IsType<PyClass>(Call(other, "Base", new PyTuple([PyBaseObject.Type]), fields));
            var child = Assert.IsType<PyClass>(Call(other, "Child", new PyTuple([parent]), Namespace()));
            var x = Assert.IsType<PyInstance>(Call(child, 8L));
            Assert.True(Is(x, parent) && Is(x, child) && Sub(child, parent) && Is(child, other));
            Assert.False(Is(child, Meta(unit, Memo)) || Is(x, other));
            Assert.Same(PyNone.Instance, Call(child, -1L));
            Assert.Same(child, PyObject.TypeOf(PyClass.InvokeTypeCall(Root, child, [-1L], [], [])));
            Assert.Equal(new object?[] { child, parent, PyBaseObject.Type }, Tuple(child, "__mro__").Items);
            Assert.Equal(42L, Call(x));
            Assert.Equal(new object?[] { "Child:8", "Child:-1" }, Log(child).Items.ToArray());
        });
    }

    [Fact]
    public void RejectDifferentSourceIdentityFakeBaseAndUnsupportedLayouts()
    {
        var unit = Origin();
        var other = Origin();
        var root = new PyTuple([PyBaseObject.Type]);
        Assert.Throws<PyNotImplementedError>(() => PyClass.BuildOwnedType(Root, "X", root, Namespace()));
        Frame(unit, () =>
        {
            var m = Meta(unit, Select);
            var ordinary = new PyClass("M");
            PyOps.FinalizeOrdinaryClass(ordinary);
            Assert.IsType<PyDict>(PyObject.GetAttr(ordinary, "__dict__"));
            Assert.False(Sub(ordinary, Root) || Is(ordinary, m));
            var cls = Assert.IsType<PyClass>(Call(m, "X", root, Namespace()));
            Frame(other, () =>
            {
                Assert.Throws<PyNotImplementedError>(() => Call(cls, 2L));
                Assert.Throws<PyNotImplementedError>(() => PyClass.InvokeTypeCall(Root, cls, [], [], []));
                Assert.Throws<PyNotImplementedError>(() => Call(m, "Y", root, Namespace()));
            });
            Assert.Throws<PyNotImplementedError>(() => PyClass.InvokeTypeCall(ordinary, cls, [], [], []));
            Assert.Throws<PyNotImplementedError>(() => PyClass.InvokeTypeCall(Root, ordinary, [], [], []));
            Assert.Throws<PyNotImplementedError>(() => PyClass.InvokeTypeCall(Root, m, [], [], []));
            Assert.Throws<PyNotImplementedError>(() => Call(m, "X", root, Namespace(false)));
            Assert.Throws<PyNotImplementedError>(() => Call(Root, "X", new PyTuple([cls]), Namespace(false)));
            Assert.Throws<PyNotImplementedError>(() => Call(m, "X", new PyTuple([ordinary]), Namespace()));
            Assert.Throws<PyNotImplementedError>(() => Call(Meta(unit, Memo), "X", new PyTuple([cls]), Namespace()));
            foreach (var (name, value) in new (string, object)[]
            {
                ("__new__", Method(unit, "__new__", Record)), ("__slots__", new PyTuple(["payload"])),
                ("__classcell__", new PyList()), ("__init__", Method(other, "__init__", Record)),
                ("__call__", Method(unit, "__call__", Select, true)), ("__prepare__", PyNone.Instance)
            })
            {
                var ns = Namespace();
                ns.Set(name, value);
                Assert.Throws<PyNotImplementedError>(() => Call(m, "X", root, ns));
                Assert.Throws<PyNotImplementedError>(() => cls.SetAttr(name, value));
            }
        });
    }
}
#endif

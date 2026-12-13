// 驻留数值根的元数据与同名用户类必须走不同的身份判定。
using System.Numerics;

namespace RyuPy.Runtime.Tests;

public sealed class PyIntegerRootTests
{
    private static object? Check(object? value, object target) =>
        PyOps.CallBuiltin("isinstance", [value, target], [], []);

    [Theory]
    [InlineData("int")]
    [InlineData("bool")]
    public void SameNameCannotImpersonateNumericRoot(string name)
    {
        var cls = (PyClass)PyOps.MakeClass(name, [], null);
        PyOps.FinalizeOrdinaryClass(cls);
        var instance = PyOps.CallValue(cls, [], [], []);
        var root = PyType.Get(name);
        Assert.Same(cls, PyObject.TypeOf(instance));
        Assert.Equal(true, Check(instance, cls));
        Assert.Equal(false, Check(instance, root));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [cls, root], [], []));
        Assert.Throws<PyTypeError>(() => Check(instance, new PyTuple([root, 0L])));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root));
    }

    private sealed class Pretender(string name) : PyNativeObject
    {
        public override string TypeName => name;
        public override object? GetAttr(string key) => throw new InvalidOperationException(key);
    }

    [Fact]
    public void InspectKindsAreIntegersWithoutTrustingNativeNames()
    {
        var integer = PyType.Get("int");
        var boolean = PyType.Get("bool");
        Assert.Equal(true, PyOps.CallBuiltin("issubclass", [PyInspectKind.Type, integer], [], []));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [PyInspectKind.Type, boolean], [], []));
        Assert.Equal(5, PyInspectKind.Values.Length);
        foreach (var kind in PyInspectKind.Values)
        {
            Assert.Equal(true, Check(kind, integer));
            Assert.Equal(false, Check(kind, boolean));
            Assert.Equal(true, Check(kind, new PyTuple([integer, 0L])));
        }
        foreach (var name in new[] { "_ParameterKind", "int", "bool" })
        {
            var fake = new Pretender(name);
            Assert.Equal(false, Check(fake, integer));
            Assert.Equal(false, Check(fake, boolean));
        }
    }

    [Fact]
    public void BooleanIsAnIntegerButNotConversely()
    {
        foreach (var value in new object[] { 0, -1L, BigInteger.One << 100 })
        {
            Assert.Equal(true, Check(value, PyType.Get("int")));
            Assert.Equal(false, Check(value, PyType.Get("bool")));
        }
        Assert.Equal(true, Check(false, PyType.Get("bool")));
        Assert.Equal(true, Check(true, PyType.Get("int")));
        Assert.Equal(false, Check(1.0, PyType.Get("int")));
    }

    [Theory]
    [InlineData("int", "object", 2)]
    [InlineData("bool", "int", 3)]
    public void BasesAndMroAreInterned(string name, string parent, int count)
    {
        var root = PyType.Get(name);
        var direct = PyType.Get(parent);
        Assert.Equal("builtins", PyObject.GetAttr(root, "__module__"));
        Assert.Same(direct, PyObject.GetAttr(root, "__base__"));
        var bases = Assert.IsType<PyTuple>(PyObject.GetAttr(root, "__bases__"));
        Assert.Same(bases, PyObject.GetAttr(root, "__bases__"));
        Assert.Same(direct, Assert.Single(bases.Items));
        var mro = Assert.IsType<PyTuple>(PyObject.GetAttr(root, "__mro__"));
        Assert.Same(mro, PyObject.GetAttr(root, "__mro__"));
        Assert.Equal(count, mro.Length);
        Assert.Same(root, mro.GetItem(0));
        Assert.Same(direct, mro.GetItem(1));
        Assert.Same(PyBaseObject.Type, mro.GetItem(count - 1));
    }
}

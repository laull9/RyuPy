// Explicit local integer layout: canonical data descriptors, real receiver, and MRO-first shadowing.
#if NATIVE_INT_SUBCLASS
using System.Numerics;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyIntSubclassDataDescriptorTests
{
    private static object Attr(object? value, string name) => PyObject.GetAttr(value, name)!;
    private static object Call(object? method, params object?[] args) =>
        PyOps.CallValue(method, args, [], [])!;
    private static object Ready(PyFunction? shadow = null)
    {
        var cls = PyOps.PrepareIntSubclass("Scalar", [PyType.Get("int")]);
        if (shadow is not null) PyObject.SetAttr(cls, shadow.Name, shadow);
        PyOps.FinalizeOrdinaryClass(cls);
        PyModuleInstances.ClassCellGuard(cls);
        return cls;
    }

    private sealed class ForeignInteger : PyForeignModuleStateTests.ForeignModule
    {
        public override object ForeignType => PyType.Get("int");
    }

    [Fact]
    public void CanonicalDataDescriptorsOverrideRawFieldsWithoutChangingStorage()
    {
        object root = PyType.Get("int");
        object cls = Ready();
        foreach (var bits in new BigInteger[] { 0, -7, BigInteger.One << 90, -(BigInteger.One << 90) + 3 })
        {
            object x = Call(cls, bits);
            Assert.Same(cls, PyObject.TypeOf(x));
            var fields = Assert.IsType<PyDict>(Attr(x, "__dict__"));
            foreach (string key in new[] { "real", "imag", "numerator", "denominator" })
            {
                object desc = Attr(root, key);
                Assert.Same(desc, Attr(cls, key));
                Assert.Same(desc, Attr(PyType.Get("bool"), key));
                Assert.Same(root, Attr(desc, "__objclass__"));
                Assert.Same(desc, Call(Attr(desc, "__get__"), PyNone.Instance, cls));
                fields.Set(key, 91L);
                var expected = key == "imag" ? BigInteger.Zero : key == "denominator" ? BigInteger.One : bits;
                foreach (object item in new[] { Attr(x, key), Call(Attr(desc, "__get__"), x, cls) })
                {
                    Assert.Same(root, PyObject.TypeOf(item));
                    Assert.NotSame(x, item);
                    Assert.Equal(expected, PyInt.ToBigInteger(item));
                }
                Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(x, key, 92L));
                Assert.Throws<PyAttributeError>(() => PyObject.DelAttr(x, key));
                Assert.Throws<PyAttributeError>(() => Call(Attr(desc, "__set__"), x, 93L));
                Assert.Throws<PyAttributeError>(() => Call(Attr(desc, "__delete__"), x));
                Assert.True(fields.TryGet(key, out var retained));
                Assert.Equal(91L, retained);
                Assert.Same(fields, Attr(x, "__dict__"));
            }
            var replacement = new PyDict();
            replacement.Set("real", 94L);
            PyObject.SetAttr(x, "__dict__", replacement);
            Assert.Same(replacement, Attr(x, "__dict__"));
            Assert.Equal(bits, PyInt.ToBigInteger(Attr(x, "real")));
            Assert.True(replacement.TryGet("real", out var raw));
            Assert.Equal(94L, raw);
        }
    }

    [Fact]
    public void OwnMethodWinsBeforeInheritedDataButExplicitRootAndUnknownReceiversStaySeparate()
    {
        var method = new PyFunction("real", PySignature.Create("real", ["self"], ["pos"], ["0"]),
            (_, _, _, _) => 71L, [], false);
        var cls = Ready(method);
        var value = Call(cls, -13L);
        var field = Assert.IsType<PyDict>(Attr(value, "__dict__"));
        var root = PyType.Get("int");
        var desc = Attr(root, "real");
        Assert.Same(method, Attr(cls, "real"));
        Assert.Equal(71L, Call(Attr(value, "real")));
        field.Set("real", 72L);
        Assert.Equal(72L, Attr(value, "real"));
        PyObject.SetAttr(value, "real", 73L);
        Assert.Equal(73L, Attr(value, "real"));
        Assert.Equal(-13L, Call(Attr(desc, "__get__"), value, cls));
        Assert.Throws<PyAttributeError>(() => Call(Attr(desc, "__set__"), value, 74L));
        Assert.Throws<PyAttributeError>(() => Call(Attr(desc, "__delete__"), value));
        Assert.True(field.TryGet("real", out var retained));
        Assert.Equal(73L, retained);
        PyObject.DelAttr(value, "real");
        Assert.Equal(71L, Call(Attr(value, "real")));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(cls, "real", method));
        var fake = new PyInstance(new PyClass("int"));
        Assert.Throws<PyTypeError>(() => Call(Attr(desc, "__get__"), fake, cls));
        Assert.Throws<PyTypeError>(() => Call(Attr(Attr(PyType.Get("float"), "real"), "__get__"), value, cls));
        var foreign = new ForeignInteger();
        Assert.Throws<PyNotImplementedError>(() => Call(Attr(desc, "__get__"), foreign, cls));
        Assert.Throws<PyNotImplementedError>(() => Call(Attr(desc, "__set__"), foreign, 0L));
        Assert.Throws<PyNotImplementedError>(() => Call(Attr(desc, "__delete__"), foreign));
        Assert.Throws<PyNotImplementedError>(() => Call(Attr(root, "as_integer_ratio"), value));
        Assert.Throws<PyAttributeError>(() => Attr(value, "as_integer_ratio"));
    }
}
#endif

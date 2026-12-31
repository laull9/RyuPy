// Only the actual canonical int/float root repr descriptors.
using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPrimitiveRootReprTests
{
    private static object? Attr(object? value, string name) => PyObject.GetAttr(value, name);
    private static object? Call(object? method, params object?[] args) => PyOps.CallValue(method, args, [], []);
    private static object? Kw(object? method, params object?[] args) => PyOps.CallValue(method, args, ["extra"], [1L]);

    [Fact]
    public void ExactRootIdentityBoundReceiverAndUnchangedInstanceBoundary()
    {
        var intType = PyOps.TypeObject("int");
        var floatType = PyOps.TypeObject("float");
        object integer = Attr(intType, "__repr__")!;
        object floating = Attr(floatType, "__repr__")!;
        Assert.NotSame(integer, floating);
        foreach (var (root, method, value, expected) in new (object, object, object, string)[]
        {
            (intType, integer, int.MinValue, "-2147483648"),
            (intType, integer, long.MinValue, "-9223372036854775808"),
            (intType, integer, true, "1"), (intType, integer, false, "0"),
            (intType, integer, -(BigInteger.One << 64), "-18446744073709551616"),
            (floatType, floating, -0.0, "-0.0"), (floatType, floating, 1e16, "1e+16"),
            (floatType, floating, double.Epsilon, "5e-324"),
            (floatType, floating, double.PositiveInfinity, "inf"),
            (floatType, floating, double.NaN, "nan"),
        })
        {
            Assert.Same(method, Attr(root, "__repr__"));
            Assert.Same(root, Attr(method, "__objclass__"));
            Assert.Same(PyType.Get("wrapper_descriptor"), PyObject.TypeOf(method));
            Assert.Same(PyType.Get("wrapper_descriptor"), Attr(method, "__class__"));
            Assert.Equal("__repr__", Attr(method, "__name__"));
            object get = Attr(method, "__get__")!;
            Assert.Same(method, Call(get, PyNone.Instance, root));
            object bound = Call(get, value, PyOps.TypeObject("str"))!;
            Assert.Same(PyType.Get("method-wrapper"), PyObject.TypeOf(bound));
            Assert.Same(PyType.Get("method-wrapper"), Attr(bound, "__class__"));
            Assert.Same(value, Attr(bound, "__self__"));
            Assert.Same(root, Attr(bound, "__objclass__"));
            Assert.Equal(Attr(method, "__qualname__"), Attr(bound, "__qualname__"));
            Assert.Equal(expected, Call(method, value));
            Assert.Equal(expected, Call(bound));
            Assert.Equal(expected, PyOps.CallMethod(root, "__repr__", [value], [], []));
            Assert.Equal(expected, Call(PyOps.PrepareMethod(root, "__repr__"), value));
            Assert.Throws<PyAttributeError>(() => Attr(value, "__repr__"));
        }
        Assert.Throws<PyAttributeError>(() => Attr(PyOps.TypeObject("bool"), "__repr__"));
        Assert.Equal("True", PyRepr.Repr(true));
        Assert.Throws<PyNotImplementedError>(() => new PyClass("Other").SetAttr("alias", integer));
    }

    [Fact]
    public void RealReceiverThenKeywordThenArityAndFixedRootDigitLimit()
    {
        var root = PyOps.TypeObject("int");
        object method = Attr(root, "__repr__")!;
        object get = Attr(method, "__get__")!;
        object bound = Call(get, 1L, root)!;
        var fake = new PyInstance(new PyClass("int"));
        Assert.Equal("descriptor '__repr__' of 'int' object needs an argument",
            Assert.Throws<PyTypeError>(() => Kw(method)).Message);
        Assert.Equal("descriptor '__repr__' requires a 'int' object but received a 'float'",
            Assert.Throws<PyTypeError>(() => Kw(method, 2.0)).Message);
        Assert.Equal("descriptor '__repr__' requires a 'int' object but received a 'float'",
            Assert.Throws<PyTypeError>(() => PyOps.CallMethod(root, "__repr__", [2.0], ["extra"], [1L])).Message);
        Assert.Equal("wrapper __repr__() takes no keyword arguments",
            Assert.Throws<PyTypeError>(() => Kw(method, 1L, 2L)).Message);
        Assert.Equal("expected 0 arguments, got 1",
            Assert.Throws<PyTypeError>(() => Call(method, 1L, 2L)).Message);
        Assert.Equal("descriptor '__repr__' for 'int' objects doesn't apply to a 'float' object",
            Assert.Throws<PyTypeError>(() => Call(get, 2.0, root)).Message);
        Assert.Equal("__get__(None, None) is invalid",
            Assert.Throws<PyTypeError>(() => Call(get, PyNone.Instance, PyNone.Instance)).Message);
        Assert.Equal("wrapper __repr__() takes no keyword arguments",
            Assert.Throws<PyTypeError>(() => Kw(bound, 2L)).Message);
        Assert.Equal("expected 0 arguments, got 1",
            Assert.Throws<PyTypeError>(() => Call(bound, 2L)).Message);
        Assert.Throws<PyTypeError>(() => Call(method, fake));
        Assert.Throws<PyTypeError>(() => Kw(Attr(PyOps.TypeObject("float"), "__repr__"), true));

        BigInteger safe = BigInteger.One << 14284;
        BigInteger over = BigInteger.One << 14285;
        Assert.Equal(4300, Assert.IsType<string>(Call(method, safe)).Length);
        Assert.Equal(4301, Assert.IsType<string>(Call(method, -safe)).Length);
        Assert.Equal("Exceeds the limit (4300 digits) for integer string conversion; use sys.set_int_max_str_digits() to increase the limit",
            Assert.Throws<PyValueError>(() => Call(method, over)).Message);
        Assert.Equal(4301, PyRepr.Repr(over).Length);
    }
}

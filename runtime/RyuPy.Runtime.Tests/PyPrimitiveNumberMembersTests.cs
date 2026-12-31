// 真实整数/浮点接收者的成员、绑定、精确比值及冷描述符边界。
using System;
using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPrimitiveNumberMembersTests
{
    private static object? Attr(object? x, string name) => PyObject.GetAttr(x, name);
    private static object? Call(object? f, params object?[] args) => PyOps.CallValue(f, args, [], []);
    private static PyTuple Ratio(object x) => Assert.IsType<PyTuple>(Call(Attr(x, "as_integer_ratio")));

    [Fact]
    public void ExactSelfAndBoolProjection()
    {
        object wide = BigInteger.Parse("123456789123456789123456789");
        object negativeZero = -0.0;
        foreach (object x in new object[] { wide, negativeZero, 23L })
        {
            Assert.Same(x, Attr(x, "real"));
            Assert.Same(x, Call(Attr(x, "conjugate")));
            Assert.Same(x, Attr(Attr(x, "conjugate"), "__self__"));
        }
        Assert.Same(wide, Attr(wide, "numerator"));
        Assert.Same(wide, Ratio(wide).Items[0]);
        Assert.Equal(1L, Ratio(wide).Items[1]);
        Assert.Equal(1L, Assert.IsType<long>(Attr(true, "real")));
        Assert.Equal(1L, Assert.IsType<long>(Call(Attr(true, "conjugate"))));
        Assert.Equal(0L, Assert.IsType<long>(Ratio(false).Items[0]));
        Assert.Equal(0.0, Assert.IsType<double>(Attr(negativeZero, "imag")));
        Assert.True(double.IsNegative(Assert.IsType<double>(Attr(negativeZero, "real"))));
        Assert.False(double.IsNegative(Assert.IsType<double>(Attr(negativeZero, "imag"))));
        Assert.Throws<PyAttributeError>(() => Attr(negativeZero, "numerator"));
    }

    [Fact]
    public void ExactFiniteRatiosAndExceptionalValues()
    {
        foreach (var (v, n, d) in new (double, BigInteger, BigInteger)[]
        {
            (0.0, 0, 1), (-0.0, 0, 1), (0.1, 3602879701896397L, 36028797018963968L),
            (-1.25, -5, 4), (double.Epsilon, 1, BigInteger.One << 1074),
            (-double.Epsilon, -1, BigInteger.One << 1074),
            (double.MaxValue, ((BigInteger.One << 53) - 1) << 971, 1),
        })
        {
            PyTuple r = Ratio(v);
            Assert.True(r.Items[0] is long or BigInteger);
            Assert.True(r.Items[1] is long or BigInteger);
            Assert.Equal(n, PyInt.ToBigInteger(r.Items[0]!));
            Assert.Equal(d, PyInt.ToBigInteger(r.Items[1]!));
        }
        Assert.Equal("cannot convert NaN to integer ratio",
            Assert.Throws<PyValueError>(() => Ratio(double.NaN)).Message);
        Assert.Equal("cannot convert Infinity to integer ratio",
            Assert.Throws<PyOverflowError>(() => Ratio(double.PositiveInfinity)).Message);
        Assert.Throws<PyOverflowError>(() => Ratio(double.NegativeInfinity));
    }

    [Fact]
    public void ClassDescriptorsBoundMembersAndExactReceiver()
    {
        var intType = PyOps.TypeObject("int");
        var boolType = PyOps.TypeObject("bool");
        var floatType = PyOps.TypeObject("float");
        object data = Attr(intType, "real")!;
        object method = Attr(intType, "conjugate")!;
        object number = BigInteger.Parse("123456789123456789");
        Assert.Same(data, Attr(boolType, "real"));
        Assert.Same(method, Attr(boolType, "conjugate"));
        Assert.Same(intType, Attr(data, "__objclass__"));
        Assert.Same(PyType.Get("getset_descriptor"), PyObject.TypeOf(data));
        Assert.Same(PyType.Get("method_descriptor"), PyObject.TypeOf(method));
        Assert.Same(number, Call(Attr(data, "__get__"), number, intType));
        Assert.Same(data, Call(Attr(data, "__get__"), PyNone.Instance, intType));
        Assert.Same(number, Call(method, number));
        Assert.Same(number, Call(Call(Attr(method, "__get__"), number, intType)));
        object bound = Attr(number, "conjugate")!;
        Assert.Same(number, Attr(bound, "__self__"));
        Assert.True(PyHash.Equal(bound, Attr(number, "conjugate")));
        Assert.Same(number, PyOps.CallMethod(number, "conjugate", [], [], []));
        Assert.Same(number, Call(PyOps.PrepareMethod(number, "conjugate")));
        Assert.Throws<PyTypeError>(() => Call(method, 1.0));
        Assert.Throws<PyTypeError>(() => Call(Attr(data, "__get__"), 1.0, floatType));
        Assert.Throws<PyTypeError>(() => Call(method));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [1L, 2L], ["x"], [3L]));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(bound, [2L], ["x"], [3L]));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Attr(floatType, "as_integer_ratio"), [true], [], []));
        var fake = new PyInstance(new PyClass("int"));
        Assert.Throws<PyAttributeError>(() => Attr(fake, "real"));
        Assert.Throws<PyTypeError>(() => Call(method, fake));
        Assert.Throws<PyNotImplementedError>(() => new PyClass("Other").SetAttr("alias", data));
        Assert.Throws<PyNotImplementedError>(() => new PyClass("Other").SetAttr("alias", method));
    }

    [Fact]
    public void ReadOnlyPropertiesAndPreviousDecimalComplexBoundaries()
    {
        object n = 7L;
        object intType = PyOps.TypeObject("int");
        object data = Attr(intType, "real")!;
        Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(n, "real", 3L));
        Assert.Throws<PyAttributeError>(() => PyObject.DelAttr(n, "real"));
        Assert.Throws<PyAttributeError>(() => Call(Attr(data, "__set__"), n, 3L));
        Assert.Throws<PyAttributeError>(() => Call(Attr(data, "__delete__"), n));
        Assert.Throws<PyTypeError>(() => PyObject.SetAttr(intType, "real", 3L));
        object dec = Call(PyDecimal.Type, "0.25")!;
        var ratio = Assert.IsType<PyTuple>(Call(Attr(dec, "as_integer_ratio")));
        Assert.Equal(2, ratio.Length);
        Assert.Equal(1L, Assert.IsType<long>(ratio.Items[0]));
        Assert.Equal(4L, Assert.IsType<long>(ratio.Items[1]));
        object z = Call(PyOps.TypeObject("complex"), 2L, -3L)!;
        Assert.Equal(2.0, Attr(z, "real"));
        Assert.Equal(-3.0, Attr(z, "imag"));
        Assert.NotSame(z, Call(Attr(z, "conjugate")));
        Assert.Throws<PyAttributeError>(() => Attr(z, "as_integer_ratio"));
    }
}

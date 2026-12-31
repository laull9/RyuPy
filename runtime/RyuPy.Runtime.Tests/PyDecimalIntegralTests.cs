using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyDecimalIntegralTests
{
    private static PyDecimal D(string text) =>
        Assert.IsType<PyDecimal>(PyDecimal.Type.Invoke([text], [], []));

    private static object? Direct(PyDecimal value, string name) =>
        PyOps.CallValue(value.GetAttr(name), [], [], []);

    [Theory]
    [InlineData("0", 0L, 0L, 0L)]
    [InlineData("-0.00", 0L, 0L, 0L)]
    [InlineData("0E+1000000000", 0L, 0L, 0L)]
    [InlineData("-0E-1000000000", 0L, 0L, 0L)]
    [InlineData("1E-1000000000", 0L, 0L, 1L)]
    [InlineData("-1E-1000000000", 0L, -1L, 0L)]
    [InlineData("0.999", 0L, 0L, 1L)]
    [InlineData("-0.999", 0L, -1L, 0L)]
    [InlineData("1.000", 1L, 1L, 1L)]
    [InlineData("-1.000", -1L, -1L, -1L)]
    [InlineData("1.001", 1L, 1L, 2L)]
    [InlineData("-1.001", -1L, -2L, -1L)]
    [InlineData("1E+3", 1000L, 1000L, 1000L)]
    public void FiniteProjectionsUseNativeIntegerSlots(string text, long trunc, long floor, long ceil)
    {
        var value = D(text);
        Assert.Equal(trunc, Assert.IsType<long>(Direct(value, "__int__")));
        Assert.Equal(trunc, Assert.IsType<long>(Direct(value, "__trunc__")));
        Assert.Equal(floor, Assert.IsType<long>(Direct(value, "__floor__")));
        Assert.Equal(ceil, Assert.IsType<long>(Direct(value, "__ceil__")));
        Assert.Equal(trunc, Assert.IsType<long>(PyOps.CallBuiltin("int", [value], [], [])));

        var math = PyMathModule.CreateAttributes();
        Assert.Equal(trunc, Assert.IsType<long>(PyOps.CallValue(math["trunc"], [value], [], [])));
        Assert.Equal(floor, Assert.IsType<long>(PyOps.CallValue(math["floor"], [value], [], [])));
        Assert.Equal(ceil, Assert.IsType<long>(PyOps.CallValue(math["ceil"], [value], [], [])));
    }

    [Fact]
    public void ExactLargeValuesAndSignedIntegerNormalization()
    {
        BigInteger n = BigInteger.Parse("123456789012345678901234567890");
        var p = D("123456789012345678901234567890.123456789");
        var m = D("-123456789012345678901234567890.123456789");
        Assert.Equal(n, Assert.IsType<BigInteger>(Direct(p, "__int__")));
        Assert.Equal(n + 1, Assert.IsType<BigInteger>(Direct(p, "__ceil__")));
        Assert.Equal(-n, Assert.IsType<BigInteger>(Direct(m, "__trunc__")));
        Assert.Equal(-n - 1, Assert.IsType<BigInteger>(Direct(m, "__floor__")));
        Assert.Equal(1234 * BigInteger.Pow(10, 128),
            Assert.IsType<BigInteger>(Direct(D("1234E+128"), "__int__")));
        Assert.Equal(-1234 * BigInteger.Pow(10, 128),
            Assert.IsType<BigInteger>(Direct(D("-1234E+128"), "__floor__")));

        var upper = D("9223372036854775807.9");
        var lower = D("-9223372036854775808.9");
        Assert.Equal(long.MaxValue, Assert.IsType<long>(Direct(upper, "__floor__")));
        Assert.Equal(new BigInteger(long.MaxValue) + 1,
            Assert.IsType<BigInteger>(Direct(upper, "__ceil__")));
        Assert.Equal(long.MinValue, Assert.IsType<long>(Direct(lower, "__ceil__")));
        Assert.Equal(new BigInteger(long.MinValue) - 1,
            Assert.IsType<BigInteger>(Direct(lower, "__floor__")));
    }

    [Theory]
    [InlineData("__int__", "expected 0 arguments, got 1", "wrapper __int__() takes no keyword arguments")]
    [InlineData("__trunc__", "Decimal.__trunc__() takes no arguments (1 given)", "Decimal.__trunc__() takes no keyword arguments")]
    [InlineData("__floor__", "Decimal.__floor__() takes no arguments (1 given)", "Decimal.__floor__() takes no keyword arguments")]
    [InlineData("__ceil__", "Decimal.__ceil__() takes no arguments (1 given)", "Decimal.__ceil__() takes no keyword arguments")]
    public void BoundNativeMethodsPreserveOwnerAndValidateArguments(string name, string extra, string keyword)
    {
        var value = D("-1.25");
        object? method = value.GetAttr(name);
        Assert.Same(value, PyObject.GetAttr(method, "__self__"));
        Assert.Equal(name, PyObject.GetAttr(method, "__name__"));
        Assert.Equal(extra, Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [1L], [], [])).Message);
        Assert.Equal(keyword, Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [], ["other"], [1L])).Message);
    }

    [Fact]
    public void PositiveExpansionIsBoundedBeforeMaterializationAndOtherSlotsStayHeld()
    {
        // The constructor preserves compact finite exponents. These conversions
        // exceed the stated result-digit limit by one; neither power is formed.
        foreach (var text in new[] { "1E+1000000", "11E+999999" })
        {
            var value = D(text);
            foreach (var name in new[] { "__int__", "__trunc__", "__floor__", "__ceil__" })
                Assert.Contains("integral result exceeds native decimal expansion limit",
                    Assert.Throws<PyNotImplementedError>(() => Direct(value, name)).Message);
        }
        var ordinary = D("-1.25");
        Assert.Throws<PyNotImplementedError>(() => PyOps.Binary(PyOps.Add, ordinary, 1L));
        Assert.Throws<PyNotImplementedError>(() => PyBuiltinFormat.Format(ordinary, ".1f", ".1f"));
        Assert.Throws<PyNotImplementedError>(() => Direct(ordinary, "__float__"));
        Assert.Throws<PyNotImplementedError>(() => Direct(ordinary, "__round__"));
    }
}

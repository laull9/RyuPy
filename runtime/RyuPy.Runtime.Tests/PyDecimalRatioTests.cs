using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyDecimalRatioTests
{
    private static PyDecimal D(string text) =>
        Assert.IsType<PyDecimal>(PyDecimal.Type.Invoke([text], [], []));

    private static PyTuple Ratio(PyDecimal value) =>
        Assert.IsType<PyTuple>(PyOps.CallValue(value.GetAttr("as_integer_ratio"), [], [], []));

    [Theory]
    [InlineData("0", 0L, 1L)]
    [InlineData("-0.00", 0L, 1L)]
    [InlineData("0E+1000000000", 0L, 1L)]
    [InlineData("-0E-1000000000", 0L, 1L)]
    [InlineData("1", 1L, 1L)]
    [InlineData("-1", -1L, 1L)]
    [InlineData("1.20", 6L, 5L)]
    [InlineData("-1.20", -6L, 5L)]
    [InlineData(".125", 1L, 8L)]
    [InlineData("-.04", -1L, 25L)]
    [InlineData("2500.000", 2500L, 1L)]
    [InlineData("123E+3", 123000L, 1L)]
    public void ExactReducedIntegerTuple(string text, long numerator, long denominator)
    {
        PyTuple result = Ratio(D(text));
        Assert.Equal(2, result.Length);
        Assert.Equal(numerator, Assert.IsType<long>(result.Items[0]));
        Assert.Equal(denominator, Assert.IsType<long>(result.Items[1]));
    }

    [Fact]
    public void WideComponentsAreExactAndCoprime()
    {
        var result = Ratio(D("123456789012345678901234567890.123456789"));
        var n = BigInteger.Parse("123456789012345678901234567890123456789");
        Assert.Equal(n, Assert.IsType<BigInteger>(result.Items[0]));
        Assert.Equal(1000000000L, Assert.IsType<long>(result.Items[1]));
        result = Ratio(D("-1234E+128"));
        Assert.Equal(-1234 * BigInteger.Pow(10, 128), Assert.IsType<BigInteger>(result.Items[0]));
        Assert.Equal(1L, Assert.IsType<long>(result.Items[1]));
        result = Ratio(D("-1E-128"));
        Assert.Equal(-1L, Assert.IsType<long>(result.Items[0]));
        Assert.Equal(BigInteger.Pow(10, 128), Assert.IsType<BigInteger>(result.Items[1]));
    }

    [Fact]
    public void BoundNativeMethodAndExpansionBoundary()
    {
        var value = D("1.20");
        object? method = value.GetAttr("as_integer_ratio");
        Assert.Same(value, PyObject.GetAttr(method, "__self__"));
        Assert.Equal("as_integer_ratio", PyObject.GetAttr(method, "__name__"));
        Assert.Equal("Decimal.as_integer_ratio() takes no arguments (1 given)",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [1L], [], [])).Message);
        Assert.Equal("Decimal.as_integer_ratio() takes no keyword arguments",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [], ["other"], [1L])).Message);
        // Neither of these just-over-limit powers is materialized.
        Assert.Contains("ratio numerator exceeds native decimal expansion limit",
            Assert.Throws<PyNotImplementedError>(() => Ratio(D("1E+1000000"))).Message);
        Assert.Contains("ratio denominator expansion exceeds native decimal expansion limit",
            Assert.Throws<PyNotImplementedError>(() => Ratio(D("-1E-1000000"))).Message);
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(value.GetAttr("as_tuple"), [], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Binary(PyOps.Add, value, 1L));
    }
}

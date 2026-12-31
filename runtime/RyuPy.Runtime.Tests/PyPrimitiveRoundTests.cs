using System;
using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPrimitiveRoundTests
{
    private static object? Round(object value, params object?[] digits) =>
        PyOps.CallBuiltin("round", [value, ..digits], [], []);

    [Fact]
    public void DecimalTieAndSignedZeroAreExact()
    {
        Assert.Equal(2.67, Assert.IsType<double>(Round(2.675, 2L)));
        Assert.Equal(-2.67, Assert.IsType<double>(Round(-2.675, 2L)));
        Assert.Equal(0.12, Assert.IsType<double>(Round(0.125, 2L)));
        Assert.Equal(0.38, Assert.IsType<double>(Round(0.375, 2L)));
        foreach (double number in new[] { -0.5, -0.0, -1e-17 })
        {
            long d = number == -1e-17 ? 16L : 0L;
            Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Assert.IsType<double>(Round(number, d))));
        }
        Assert.Equal(1e-17, Assert.IsType<double>(Round(1e-17, 17L)));
    }

    [Fact]
    public void Binary64BoundariesAndHugePrimitiveDigits()
    {
        BigInteger huge = BigInteger.Pow(10, 100);
        Assert.Equal(double.MaxValue, Assert.IsType<double>(Round(double.MaxValue, huge)));
        Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Assert.IsType<double>(Round(-1.25, -huge))));
        Assert.Equal(0.0, Assert.IsType<double>(Round(double.Epsilon, 323L)));
        Assert.Equal(double.Epsilon, Assert.IsType<double>(Round(double.Epsilon, 324L)));
        Assert.Equal(1e308, Assert.IsType<double>(Round(1.1e308, -308L)));
        Assert.Equal("rounded value too large to represent",
            Assert.Throws<PyOverflowError>(() => Round(double.MaxValue, -308L)).Message);
        Assert.Equal(BigInteger.One << 100, Assert.IsType<BigInteger>(Round(Math.ScaleB(1.0, 100))));
        Assert.Equal(BigInteger.One << 100, Assert.IsType<BigInteger>(Round(Math.ScaleB(1.0, 100), (object?)null)));
    }

    [Fact]
    public void IntegersBooleansAndOmittedPrecision()
    {
        Assert.Equal(1L, Round(true, 2L));
        Assert.Equal(0L, Round(false));
        Assert.Equal(120L, Round(125L, -1L));
        Assert.Equal(140L, Round(135L, -1L));
        Assert.Equal(-120L, Round(-125L, -1L));
        Assert.Equal(-140L, Round(-135L, -1L));
        Assert.Equal(2L, Round(2.5, (object?)null));
        Assert.Equal(2.0, Assert.IsType<double>(Round(2.5, false)));
        BigInteger n = BigInteger.Pow(10, 70) + 5 * BigInteger.Pow(10, 40);
        Assert.Equal(BigInteger.Pow(10, 70), Round(n, -41L));
        Assert.Equal(n, Round(n, BigInteger.Pow(10, 100)));
        Assert.Equal(0L, Round(n, -BigInteger.Pow(10, 100)));
    }

    [Fact]
    public void NonfiniteErrorsValidatePrecisionFirst()
    {
        Assert.True(double.IsNaN(Assert.IsType<double>(Round(double.NaN, 2L))));
        Assert.Equal(double.NegativeInfinity, Round(double.NegativeInfinity, 2L));
        Assert.Equal("cannot convert float NaN to integer",
            Assert.Throws<PyValueError>(() => Round(double.NaN)).Message);
        Assert.Equal("cannot convert float infinity to integer",
            Assert.Throws<PyOverflowError>(() => Round(double.PositiveInfinity, (object?)null)).Message);
        Assert.Equal("'str' object cannot be interpreted as an integer",
            Assert.Throws<PyTypeError>(() => Round(double.NaN, "bad")).Message);
        Assert.Equal("'float' object cannot be interpreted as an integer",
            Assert.Throws<PyTypeError>(() => Round(125L, 1.5)).Message);
    }
}

using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyRangeIntegerIndexTests
{
    [Fact]
    public void PrimitiveIntegerKeysAndBounds()
    {
        var r = new PyRange(2, 12, 3);
        Assert.Equal(2L, PyOps.GetItem(r, 0));
        Assert.Equal(5L, PyOps.GetItem(r, true));
        Assert.Equal(2L, PyOps.GetItem(r, false));
        Assert.Equal(11L, PyOps.GetItem(r, -1L));
        Assert.Equal(2L, PyOps.GetItem(r, new BigInteger(-4)));
        Assert.Same(PyInt.Box(2L), PyOps.GetItem(r, 0L));
        Assert.Equal("range object index out of range",
            Assert.Throws<PyIndexError>(() => PyOps.GetItem(r, -5L)).Message);
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(new PyRange(2, 1, 1), 0L));
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(r, BigInteger.One << 100));
        Assert.Throws<PyTypeError>(() => PyOps.GetItem(r, "1"));
        Assert.Throws<PyTypeError>(() => PyOps.GetItem(r, 1.0));
    }

    [Fact]
    public void WideCountAndMinStepDoNotNarrowLengthOrIndex()
    {
        var n = (BigInteger.One << 64) - 1;
        var r = new PyRange(long.MinValue, long.MaxValue, 1);
        Assert.Throws<PyOverflowError>(() => r.Length);
        Assert.Equal(0L, PyOps.GetItem(r, BigInteger.One << 63));
        Assert.Equal(long.MaxValue - 1, PyOps.GetItem(r, n-1));
        Assert.Equal(long.MinValue, PyOps.GetItem(r, -n));
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(r, n));
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(r, -n-1));
        var down = new PyRange(long.MaxValue, long.MinValue, -1);
        Assert.Equal(-1L, PyOps.GetItem(down, BigInteger.One << 63));
        Assert.Equal(long.MinValue + 1, PyOps.GetItem(down, n-1));
        Assert.Equal(long.MaxValue, PyOps.GetItem(down, -n));
        var minStep = new PyRange(long.MaxValue, long.MinValue, long.MinValue);
        Assert.Equal(-1L, PyOps.GetItem(minStep, -1L));
        Assert.Equal(long.MaxValue, PyOps.GetItem(minStep, -2L));
        Assert.Throws<PyIndexError>(() => PyOps.GetItem(minStep, 2L));
    }
}

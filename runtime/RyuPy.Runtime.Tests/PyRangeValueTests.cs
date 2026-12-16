namespace RyuPy.Runtime.Tests;

public class PyRangeValueTests
{
    [Theory]
    [InlineData(0L, 0L, 1L, 0L)]
    [InlineData(7L, 1L, 1L, 0L)]
    [InlineData(1L, 7L, -1L, 0L)]
    [InlineData(1L, 7L, 2L, 3L)]
    [InlineData(7L, 1L, -2L, 3L)]
    [InlineData(0L, long.MaxValue, 1L, long.MaxValue)]
    [InlineData(0L, long.MaxValue, 2L, 4611686018427387904L)]
    [InlineData(long.MaxValue, long.MinValue, long.MinValue, 2L)]
    [InlineData(long.MinValue, long.MaxValue, long.MaxValue, 3L)]
    public void TruthAndLength(long start, long stop, long step, long count)
    {
        var range = new PyRange(start, stop, step);
        Assert.Equal(count > 0, PyOps.Truthy(range));
        Assert.Equal(count, range.Length);
        Assert.Equal(count, PyOps.Len(range));
        Assert.Equal(count, PyOps.CallBuiltin("len", [range], [], []));
    }

    [Theory]
    [InlineData(long.MinValue, long.MaxValue, 1L)]
    [InlineData(long.MaxValue, long.MinValue, -1L)]
    [InlineData(long.MinValue, long.MaxValue, 2L)]
    [InlineData(long.MaxValue, long.MinValue, -2L)]
    public void WideLengthDoesNotPreventIteration(long start, long stop, long step)
    {
        var range = new PyRange(start, stop, step);
        Assert.True(PyOps.Truthy(range));
        Assert.Throws<PyOverflowError>(() => PyOps.Len(range));
        Assert.Throws<PyOverflowError>(() => PyOps.CallBuiltin("len", [range], [], []));
        var it = PyIter.Create(range);
        Assert.True(it.MoveNext());
        Assert.Equal(start, it.Current());
    }

    [Fact]
    public void BoundedSuccessorsAndStickyExhaustion()
    {
        Check(new PyRange(long.MaxValue - 1, long.MaxValue, 2), long.MaxValue - 1);
        Check(new PyRange(long.MinValue + 1, long.MinValue, -2), long.MinValue + 1);
        Check(new PyRange(long.MaxValue, long.MinValue, long.MinValue), long.MaxValue, -1L);
        Check(new PyRange(long.MinValue, long.MaxValue, long.MaxValue), long.MinValue, -1L, long.MaxValue - 1);
        Check(new PyRange(0, long.MinValue, long.MinValue), 0L);
        Check(new PyRange(2, 2, -1));
        Assert.Throws<PyValueError>(() => new PyRange(1, 2, 0));
    }

    private static void Check(PyRange range, params long[] expected)
    {
        var it = PyIter.Create(range);
        foreach (long item in expected)
        {
            Assert.True(it.MoveNext());
            Assert.Equal(item, it.Current());
        }
        Assert.False(it.MoveNext());
        Assert.False(it.MoveNext());
    }
}

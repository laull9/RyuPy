using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyRangeReverseTests
{
    private static IPyIterator Reverse(PyRange range) =>
        Assert.IsAssignableFrom<IPyIterator>(PyOps.CallBuiltin("reversed", [range], [], []));

    [Fact]
    public void SignedEndpointAndMinStepRemainExact()
    {
        var a = Reverse(new PyRange(long.MaxValue, long.MinValue, long.MinValue));
        Assert.True(a.MoveNext());
        Assert.Equal(-1L, a.Current());
        Assert.True(a.MoveNext());
        Assert.Equal(long.MaxValue, a.Current());
        Assert.False(a.MoveNext());
        Assert.False(a.MoveNext());
        var b = Reverse(new PyRange(long.MinValue, long.MaxValue, long.MaxValue));
        Assert.True(b.MoveNext());
        Assert.Equal(long.MaxValue - 1, b.Current());
        Assert.True(b.MoveNext());
        Assert.Equal(-1L, b.Current());
        Assert.True(b.MoveNext());
        Assert.Equal(long.MinValue, b.Current());
        Assert.False(b.MoveNext());
        Assert.False(Reverse(new PyRange(long.MinValue, long.MaxValue, long.MinValue)).MoveNext());
    }

    [Fact]
    public void BoundedReverseCursorsAreIndependentAndForwardUnaffected()
    {
        var range = new PyRange(0, 16384, 1);
        var a = Reverse(range);
        var b = Reverse(range);
        Assert.NotSame(a, b);
        Assert.Same(a, PyIter.Create(a));
        Assert.Same(b, PyIter.Create(b));
        Assert.True(a.MoveNext());
        Assert.True(a.MoveNext());
        Assert.Equal(16382L, a.Current());
        Assert.True(b.MoveNext());
        Assert.Equal(16383L, b.Current());
        Assert.True(b.MoveNext());
        Assert.Equal(16382L, b.Current());
        Assert.Equal(16384L, range.Length);
        var forward = new PyRangeIter(range);
        Assert.True(forward.MoveNext());
        Assert.Equal(0L, forward.Current());
    }
}

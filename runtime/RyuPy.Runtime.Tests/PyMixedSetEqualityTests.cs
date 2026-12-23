using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyMixedSetEqualityTests
{
    private static void Same(object left, object right, bool equal)
    {
        Assert.Equal(equal, PyOps.Compare(PyOps.Eq, left, right));
        Assert.Equal(!equal, PyOps.Compare(PyOps.Ne, left, right));
        Assert.Equal(equal, PyOps.Compare(PyOps.Eq, right, left));
        Assert.Equal(!equal, PyOps.Compare(PyOps.Ne, right, left));
    }

    [Fact]
    public void ActualMixedRootsShareValueEqualityIncludingNestedSafeKeys()
    {
        Same(new PySet(), new PyFrozenSet([]), true);
        Same(new PySet([1L]), new PyFrozenSet([true]), true);
        Same(new PySet([1L, "x"]), new PyFrozenSet([2L, "x"]), false);
        Same(new PySet([1L]), new PyFrozenSet([1L, 2L]), false);
        var a = new PyFrozenSet([1L, "a"]);
        var b = new PyFrozenSet(["a", 1L]);
        Same(new PySet([a]), new PyFrozenSet([b]), true);
        object shared = double.NaN;
        Same(new PySet([shared]), new PyFrozenSet([shared]), true);
        Same(new PySet([shared]), new PyFrozenSet([(object)double.NaN]), false);
        // Same-type equality stays on the pre-existing SetEquals path.
        Same(new PySet([1L]), new PySet([true]), true);
        Same(new PyFrozenSet([1L]), new PyFrozenSet([true]), true);
    }

    [Fact]
    public void ActualUnprovenKeyEqualityRetainsOnlySizeAndEmptyShortCircuit()
    {
        object opaque = new PyClass("UnprovenKey");
        var a = new PySet([opaque]);
        var b = new PyFrozenSet([opaque]);
        Same(a, new PyFrozenSet([]), false);
        Same(new PySet(), b, false);
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Eq, a, b));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Ne, b, a));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Eq, new PySet([7L]), b));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Ne, new PyFrozenSet([7L]), a));
    }
}

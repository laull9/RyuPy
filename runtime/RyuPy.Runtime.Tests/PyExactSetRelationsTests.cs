using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyExactSetRelationsTests
{
    private static void Relations(object a, object b, bool lt, bool le, bool gt, bool ge)
    {
        Assert.Equal(lt, PyOps.Compare(PyOps.Lt, a, b));
        Assert.Equal(le, PyOps.Compare(PyOps.Le, a, b));
        Assert.Equal(gt, PyOps.Compare(PyOps.Gt, a, b));
        Assert.Equal(ge, PyOps.Compare(PyOps.Ge, a, b));
    }

    [Fact]
    public void PartialOrderUsesMembershipInsteadOfTotalCardinalityOrder()
    {
        Relations(new PySet([1L]), new PyFrozenSet([1L, 2L]), true, true, false, false);
        Relations(new PySet([1L, 2L]), new PyFrozenSet([1L]), false, false, true, true);
        Relations(new PyFrozenSet([1L, 2L]), new PySet([1L, 3L]), false, false, false, false);
        Relations(new PyFrozenSet([1L, 2L]), new PySet([3L]), false, false, false, false);
        Relations(new PySet([1L]), new PyFrozenSet([true]), false, true, false, true);
        Relations(new PySet(), new PyFrozenSet([]), false, true, false, true);
        Relations(new PySet(), new PyFrozenSet([1L]), true, true, false, false);
        Assert.Throws<PyTypeError>(() => PyOps.Compare(PyOps.Le, new PySet(), 1L));
    }

    [Fact]
    public void ExactNestedFrozenKeysAndSharedNanUseRealContainerMembership()
    {
        object shared = double.NaN;
        Relations(new PySet([shared]), new PyFrozenSet([shared]), false, true, false, true);
        Relations(new PySet([shared]), new PySet([(object)double.NaN]), false, false, false, false);
        var a = new PyFrozenSet([2L, 3L]);
        var b = new PyFrozenSet([3L, 2L]);
        Relations(new PySet([a]), new PyFrozenSet([b, "more"]), true, true, false, false);
    }

    [Fact]
    public void UnprovenKeysDoNotAcquireCachedHashOrderingAuthority()
    {
        object key = new PyClass("UnprovenKey");
        var a = new PySet([key]);
        var b = new PySet([1L]);
        var empty = new PySet();
        Relations(a, empty, false, false, true, true);
        Relations(empty, a, true, true, false, false);
        Assert.False(PyOps.Compare(PyOps.Lt, a, b));
        Assert.False(PyOps.Compare(PyOps.Gt, a, b));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Le, a, b));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Le, b, a));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Le, a, a));
        var nested = new PySet([new PyFrozenSet([key])]);
        Assert.Throws<PyNotImplementedError>(() => PyOps.Compare(PyOps.Ge, nested, b));
    }
}

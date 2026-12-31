// 临时enumerate分量分离的协议与ABI：推进时捕获内层当前值恰好一次，索引仍为原有新盒。
using System.Numerics;
using RyuPy.Runtime;
namespace RyuPy.Runtime.Tests;
public class PyComprehensionOpsTests
{
    private sealed class Probe : IPyIterator
    {
        internal int Reads;
        internal readonly object Value = new();
        public bool MoveNext() => true;
        public object? Current() { Reads++; return Value; }
    }
    [Fact]
    public void ExactComponentsPreserveOrderAndIdentity()
    {
        var inner = new Probe(); var iterator = new PyEnumerateIter(inner, 1000);
        Assert.True(PyOps.IsEnumerateIterator(iterator));
        Assert.False(PyOps.IsEnumerateIterator(new PyList()));
        Assert.True(iterator.MoveNext());
        // 显式 next 可能不填内层 Current；enumerate 在推进时读取并保存实际返回项。
        Assert.Equal(1, inner.Reads);
        Assert.Equal(1000L, PyOps.EnumerateCurrentIndex(iterator));
        Assert.Equal(1, inner.Reads);
        Assert.Same(inner.Value, PyOps.EnumerateCurrentValue(iterator));
        Assert.Equal(1, inner.Reads);
        Assert.True(iterator.MoveNext());
        Assert.Equal(2, inner.Reads);
        Assert.Equal(1001L, PyOps.EnumerateCurrentIndex(iterator));
        Assert.Same(inner.Value, PyOps.EnumerateCurrentValue(iterator));
        Assert.Equal(2, inner.Reads);
    }
    private sealed class FiniteProbe : IPyIterator
    {
        internal int Moves;
        internal int Reads;
        internal readonly object Value = new();
        public bool MoveNext() => ++Moves <= 2;
        public object? Current() { Reads++; return Value; }
    }

    [Fact]
    public void EnumeratePromotesOnlyAfterSuccessfulReadAndRetainsPayload()
    {
        var inner = new FiniteProbe();
        var iterator = new PyEnumerateIter(inner, long.MaxValue);
        Assert.True(iterator.MoveNext());
        Assert.Equal(long.MaxValue, Assert.IsType<long>(PyOps.EnumerateCurrentIndex(iterator)));
        Assert.Same(inner.Value, PyOps.EnumerateCurrentValue(iterator));
        Assert.True(iterator.MoveNext());
        var expected = (BigInteger)long.MaxValue + 1;
        Assert.Equal(expected, Assert.IsType<BigInteger>(PyOps.EnumerateCurrentIndex(iterator)));
        Assert.Same(inner.Value, PyOps.EnumerateCurrentValue(iterator));
        Assert.False(iterator.MoveNext());
        Assert.Equal(expected, Assert.IsType<BigInteger>(PyOps.EnumerateCurrentIndex(iterator)));
        Assert.False(iterator.MoveNext());
        Assert.Equal(4, inner.Moves);
        Assert.Equal(2, inner.Reads);
    }

    [Fact]
    public void EnumerateExactWideStartsWorkThroughBothBindingForms()
    {
        foreach (bool keyword in new[] { false, true })
        {
            foreach (BigInteger start in new[] { (BigInteger)long.MinValue - 1, (BigInteger)long.MaxValue + 1, BigInteger.One << 100, -(BigInteger.One << 100) })
            {
                var inner = new FiniteProbe();
                var iterator = Assert.IsType<PyEnumerateIter>(keyword
                    ? PyOps.CallBuiltin("enumerate", [inner], ["start"], [start])
                    : PyOps.CallBuiltin("enumerate", [inner, start], [], []));
                Assert.True(iterator.MoveNext());
                Assert.Equal(start, Assert.IsType<BigInteger>(PyOps.EnumerateCurrentIndex(iterator)));
                Assert.Same(inner.Value, PyOps.EnumerateCurrentValue(iterator));
                Assert.True(iterator.MoveNext());
                if (start == (BigInteger)long.MinValue - 1)
                    Assert.Equal(long.MinValue, Assert.IsType<long>(PyOps.EnumerateCurrentIndex(iterator)));
                else
                    Assert.Equal(start + 1, Assert.IsType<BigInteger>(PyOps.EnumerateCurrentIndex(iterator)));
                Assert.Same(inner.Value, PyOps.EnumerateCurrentValue(iterator));
                Assert.False(iterator.MoveNext());
                Assert.Equal(3, inner.Moves);
                Assert.Equal(2, inner.Reads);
            }
        }
    }

    [Fact]
    public void CompilerAbiUsesExactBooleanAndObjectResults()
    {
        Assert.Equal(typeof(bool), typeof(PyOps).GetMethod("IsEnumerateIterator")!.ReturnType);
        Assert.Equal(typeof(object), typeof(PyOps).GetMethod("EnumerateCurrentIndex")!.ReturnType);
        Assert.Equal(typeof(object), typeof(PyOps).GetMethod("EnumerateCurrentValue")!.ReturnType);
    }

    [Fact]
    public void PrivateRangeCapacityIsBoundedAndDoesNotConsume()
    {
        var range = new PyRangeIter(new PyRange(10, -1, -2));
        var empty = (PyList)PyOps.MakeComprehensionList(range);
        Assert.Equal(0, empty.Count); Assert.Equal(6, empty.Items.Capacity);
        Assert.True(range.MoveNext()); Assert.Equal(10L, range.Current());
        Assert.Equal(5, ((PyList)PyOps.MakeComprehensionList(range)).Items.Capacity);
        var wide = new PyRangeIter(new PyRange(0, long.MaxValue, 1));
        Assert.Equal(65536, ((PyList)PyOps.MakeComprehensionList(wide)).Items.Capacity);
        var negative = new PyRangeIter(new PyRange(long.MaxValue, long.MinValue, long.MinValue));
        Assert.Equal(2, ((PyList)PyOps.MakeComprehensionList(negative)).Items.Capacity);
        var probe = new Probe();
        Assert.Equal(0, ((PyList)PyOps.MakeComprehensionList(probe)).Count);
        Assert.Equal(0, probe.Reads);
    }
}

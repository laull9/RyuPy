// 切片写回的校验与迭代顺序：错误优先级、可重入的右值、失败原子性及同源快照。
namespace RyuPy.Runtime.Tests;

public sealed class PyListSliceAssignmentTests
{
    // 第一次取值修改目标长度；不能用预先构造的数组替代这个可观察的推进点。
    private sealed class GrowingSource(PyList target, params long[] values) : IPyIterator
    {
        public int Moves { get; private set; }

        public bool MoveNext()
        {
            if (Moves++ == 0) target.Append(30L);
            return Moves <= values.Length;
        }

        public object Current() => values[Moves - 1];
    }

    [Fact]
    public void ZeroStepPrecedesNonIterableError()
    {
        var list = new PyList([10L, 20L]);
        Assert.Throws<PyValueError>(() => PyOps.SetItem(list, new PySlice(null, null, 0L), 42L));
        Assert.Equal(new object?[] { 10L, 20L }, list.Items);
    }

    [Fact]
    public void InvalidSlicePrecedesReplacementIteration()
    {
        var list = new PyList([10L, 20L]);
        var source = new GrowingSource(list, 99L);
        var zero = new PySlice(null, null, 0L);
        Assert.Throws<PyValueError>(() => PyOps.SetItem(list, zero, source));
        Assert.Equal(0, source.Moves);
        Assert.Throws<PyTypeError>(() => list.SetSlice(new PySlice("x", null, 1L), source));
        Assert.Throws<PyTypeError>(() => list.SetSlice(new PySlice(null, "x", null), source));
        Assert.Throws<PyTypeError>(() => list.SetSlice(new PySlice(null, null, "x"), source));
        Assert.Equal(0, source.Moves);
        Assert.Equal(new object?[] { 10L, 20L }, list.Items);
    }

    [Fact]
    public void ContiguousSliceNormalizesAfterIteration()
    {
        var list = new PyList([10L, 20L]);
        var source = new GrowingSource(list, 99L);
        list.SetSlice(new PySlice(-1L, null, null), source);
        Assert.Equal(2, source.Moves);
        Assert.Equal(new object?[] { 10L, 20L, 99L }, list.Items);
    }

    [Fact]
    public void ExtendedSliceChecksTheNewLengthBeforeWriting()
    {
        var list = new PyList([10L, 20L]);
        var stride = new PySlice(null, null, 2L);
        list.SetSlice(stride, new GrowingSource(list, 9L, 8L));
        Assert.Equal(new object?[] { 9L, 20L, 8L }, list.Items);

        // 右值的 append 已发生；扩展切片长度错时不能写入任一替换元素。
        var other = new PyList([10L, 20L]);
        Assert.Throws<PyValueError>(() => other.SetSlice(stride, new GrowingSource(other, 9L)));
        Assert.Equal(new object?[] { 10L, 20L, 30L }, other.Items);
    }

    [Fact]
    public void ReverseSelfAssignmentTakesASnapshot()
    {
        var list = new PyList([10L, 20L, 30L]);
        list.SetSlice(new PySlice(null, null, -1L), list);
        Assert.Equal(new object?[] { 30L, 20L, 10L }, list.Items);
        Assert.Empty(list.GetSlice(new PySlice(null, -1L, -1L)).Items);
    }
}

// 慢游标跨段、回收、共享元素身份以及前沿重入。真实参数与用户迭代协议另用 CP 差分。
using System;
using System.Runtime.CompilerServices;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyTeeTests
{
    private sealed class Items : IPyIterator
    {
        internal int Calls;
        internal Action<int>? OnMove;
        private object? value;
        public bool MoveNext()
        {
            Calls++;
            OnMove?.Invoke(Calls);
            value = new object();
            return true;
        }
        public object? Current() => value;
    }

    private static object?[] Tee(object? source, long n = 2) =>
        ((PyTuple)PyOps.CallValue(PyItertools.CreateAttributes()["tee"], [source, n], [], [])!).Items;

    private static IPyIterator Cursor(object? item) => Assert.IsAssignableFrom<IPyIterator>(item);
    private static void Advance(IPyIterator cursor, int n)
    {
        for (int i = 0; i < n; i++) Assert.True(cursor.MoveNext());
    }

    [Fact]
    public void NoReadBeforeDemandAndSharedReadsKeepIdentity()
    {
        Assert.Empty(Tee(null, 0));
        Assert.Throws<PyValueError>(() => Tee(null, -1));
        Assert.Throws<PyMemoryError>(() => Tee(null, long.MaxValue));
        var source = new Items();
        var forks = Tee(source);
        var left = Cursor(forks[0]);
        var right = Cursor(forks[1]);
        Assert.Equal(0, source.Calls);
        Assert.Same(PyItertools.CreateAttributes()["_tee"], PyObject.TypeOf(left));
        Advance(left, 1);
        Advance(right, 1);
        Assert.Same(left.Current(), right.Current());
        Assert.Equal(1, source.Calls);
    }

    [Fact]
    public void ReentryCanReadPublishedItemsButNotAdvanceAnActiveSource()
    {
        var source = new Items();
        var forks = Tee(source);
        var active = Cursor(forks[0]);
        var slow = Cursor(forks[1]);
        Advance(active, 1);
        object? first = active.Current();
        source.OnMove = _ =>
        {
            Advance(slow, 1);
            Assert.Same(first, slow.Current());
            Assert.Throws<PyRuntimeError>(() => slow.MoveNext());
            throw new PyValueError("retry");
        };
        Assert.Throws<PyValueError>(() => active.MoveNext());
        source.OnMove = null;
        Advance(slow, 1);
        Advance(active, 1);
        Assert.Same(slow.Current(), active.Current());
        Assert.Equal(3, source.Calls);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static WeakReference Take(IPyIterator cursor)
    {
        Advance(cursor, 1);
        return new WeakReference(cursor.Current());
    }

    private static void Collect()
    {
        GC.Collect();
        GC.WaitForPendingFinalizers();
        GC.Collect();
    }

    [Fact]
    public void LastReaderReleasesFirstChunkOnThe58thItemAsIn312()
    {
        var source = new Items();
        var forks = Tee(source);
        var fast = Cursor(forks[0]);
        var slow = Cursor(forks[1]);
        WeakReference first = Take(fast);
        Advance(fast, 200);
        Advance(slow, 57);
        Collect();
        Assert.True(first.IsAlive);
        Advance(slow, 1);
        Collect();
        Assert.False(first.IsAlive);
        GC.KeepAlive(fast);
        GC.KeepAlive(slow);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (IPyIterator, WeakReference, WeakReference) DropSlowCursor()
    {
        var forks = Tee(new Items());
        var fast = Cursor(forks[0]);
        WeakReference first = Take(fast);
        Advance(fast, 10000);
        return (fast, first, new WeakReference(forks[1]));
    }

    [Fact]
    public void AbandonedCursorDoesNotNeedAnotherReadToReleaseThePrefix()
    {
        var (fast, item, slow) = DropSlowCursor();
        Collect();
        Assert.False(slow.IsAlive);
        Assert.False(item.IsAlive);
        GC.KeepAlive(fast);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (IPyIterator, WeakReference) Fork(IPyIterator input)
    {
        var child = Cursor(Tee(input, 1)[0]);
        Assert.NotSame(input, child);
        return (child, new WeakReference(input));
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (IPyIterator, WeakReference) CreateNested() =>
        Fork(Cursor(Tee(new Items(), 1)[0]));

    [Fact]
    public void ReTeeDoesNotKeepThePreviousCursorAlive()
    {
        var (child, old) = CreateNested();
        Collect();
        Assert.False(old.IsAlive);
        Advance(child, 2);
    }
}

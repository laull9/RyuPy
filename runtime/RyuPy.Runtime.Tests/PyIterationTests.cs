// 迭代协议回归：__iter__ 的返回对象不应再次求迭代器，且必须验证 __next__。
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyIterationTests
{
    private static PyFunction Fn(string name, PyCall body) => new(
        name, PySignature.Create(name, ["self"], ["pos"], ["0"]), body, []);

    [Fact]
    public void ReturnedIteratorDoesNotRepeatIterSideEffects()
    {
        int calls = 0;
        var counterClass = (PyClass)PyOps.MakeClass("Counter", [], null);
        counterClass.SetAttr("__iter__", Fn("__iter__", (_, args, _, _) => { calls++; return args[0]; }));
        counterClass.SetAttr("__next__", Fn("__next__", (_, _, _, _) => 7L));
        var counter = (PyInstance)counterClass.Invoke([], [], [])!;
        var sourceClass = (PyClass)PyOps.MakeClass("Source", [], null);
        sourceClass.SetAttr("__iter__", Fn("__iter__", (_, _, _, _) => counter));
        var source = (PyInstance)sourceClass.Invoke([], [], [])!;
        IPyIterator iterator = PyIter.Create(source);
        Assert.Equal(0, calls);
        Assert.True(iterator.MoveNext());
        Assert.Equal(7L, iterator.Current());
    }

    [Fact]
    public void IterableResultWithoutNextIsRejectedImmediately()
    {
        var cls = (PyClass)PyOps.MakeClass("Invalid", [], null);
        cls.SetAttr("__iter__", Fn("__iter__", (_, _, _, _) => new PyList([])));
        var value = (PyInstance)cls.Invoke([], [], [])!;
        var error = Assert.Throws<PyTypeError>(() => PyIter.Create(value));
        Assert.Equal("iter() returned non-iterator of type 'list'", error.Message);
    }

    private static PyZipIter Zip(params object?[] values) =>
        Assert.IsType<PyZipIter>(PyOps.CallBuiltin("zip", values, [], []));

    private static object?[] Row(PyZipIter zip)
    {
        Assert.True(zip.MoveNext());
        return Assert.IsType<PyTuple>(zip.Current()).Items;
    }

    [Fact]
    public void ZipCapturesSharedCursorValuesBeforeAdvancingAgain()
    {
        var input = PyIter.Create(new PyList([1L, 2L, 3L, 4L, 5L]));
        var zip = Zip(input, input);
        var first = Row(zip);
        Assert.Equal(new object?[] { 3L, 4L }, Row(zip));
        Assert.Equal(new object?[] { 1L, 2L }, first);
        Assert.False(zip.MoveNext());
        Assert.False(input.MoveNext());
    }

    [Fact]
    public void ZipReadsEachSlotEvenWhenAnotherCursorIntervenes()
    {
        var shared = PyIter.Create("abcd");
        var middle = PyIter.Create("xyz");
        var zip = Zip(shared, middle, shared);
        Assert.Equal(new object?[] { "a", "x", "b" }, Row(zip));
        Assert.Equal(new object?[] { "c", "y", "d" }, Row(zip));
        Assert.False(zip.MoveNext());
        Assert.True(middle.MoveNext());
        Assert.Equal("z", middle.Current());
    }

    private sealed class RetryIterator : IPyIterator
    {
        public int Calls;
        public bool MoveNext()
        {
            if (++Calls == 2) throw new PyValueError("retry");
            return Calls <= 5;
        }
        public object? Current() => (long)(Calls == 1 ? 1 : Calls - 1);
    }

    [Fact]
    public void ZipDiscardsOnlyTheFailedRowAndDoesNotReplayValues()
    {
        var input = new RetryIterator();
        var zip = Zip(input, input);
        Assert.Equal(0, input.Calls);
        Assert.Throws<PyValueError>(() => zip.MoveNext());
        Assert.Equal(new object?[] { 2L, 3L }, Row(zip));
        Assert.False(zip.MoveNext());
        Assert.Equal(6, input.Calls);
        Assert.False(zip.MoveNext());
    }

    [Fact]
    public void ZipWithTheSameReiterableStartsIndependentCursors()
    {
        var input = new PyList([1L, 2L]);
        var zip = Zip(input, input);
        Assert.Equal(new object?[] { 1L, 1L }, Row(zip));
        Assert.Equal(new object?[] { 2L, 2L }, Row(zip));
        Assert.False(zip.MoveNext());
        Assert.False(Zip().MoveNext());
    }
}

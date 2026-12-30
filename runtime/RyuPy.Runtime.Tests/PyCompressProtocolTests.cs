// 本地真实类型、消费顺序、异常及重入；CP/JIT/AOT 原始用例另行差分。
using System;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyCompressProtocolTests
{
    private static PyNativeType Root => Assert.IsType<PyNativeType>(PyItertools.CreateAttributes()["compress"]);
    private static object New(object? data, object? selectors) =>
        PyOps.CallValue(Root, [data, selectors], [], [])!;
    private static object? Call(object? target, params object?[] args) => PyOps.CallValue(target, args, [], []);
    private static object? Next(params object?[] args) => PyOps.CallBuiltin("next", args, [], []);

    [Fact]
    public void RealTypeAndLiveInputs()
    {
        var item = new PyList([]);
        var data = new PyList([item, 2L]);
        var selectors = new PyList([true, false]);
        object cursor = New(data, selectors);
        Assert.Same(Root, PyObject.TypeOf(cursor));
        Assert.Same(Root, PyObject.GetAttr(cursor, "__class__"));
        Assert.Same(PyType.Get("type"), PyObject.TypeOf(Root));
        Assert.True(Root.Accepts(cursor));
        Assert.False(Root.Accepts(new Cursor(() => 0L)));
        Assert.Equal("<class 'itertools.compress'>", PyRepr.Repr(Root));
        Assert.Same(cursor, PyIter.Create(cursor));
        Assert.Same(cursor, Call(PyObject.GetAttr(cursor, "__iter__")));
        data.Items.Add(3L);
        selectors.Items.Add(true);
        Assert.Same(item, Next(cursor));
        Assert.Equal(3L, Call(PyObject.GetAttr(cursor, "__next__")));
        Assert.Equal("end", Next(cursor, "end"));
        Assert.Throws<PyAttributeError>(() => Root.GetAttr("__next__"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(cursor, "__reduce__"));
    }

    [Fact]
    public void BindingDoesNotConsumeAndSelectorExhaustionConsumesOneData()
    {
        int calls = 0;
        var data = new Cursor(() => ++calls);
        var flags = new PyTuple([true]);
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [data], ["data"], [flags]));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [data, flags, flags], [], []));
        object cursor = PyOps.CallValue(Root, [], ["selectors", "data"], [flags, data])!;
        Assert.Equal(0, calls);
        Assert.Equal(1, Next(cursor));
        Assert.Equal("end", Next(cursor, "end"));
        Assert.Equal("end", Next(cursor, "end"));
        Assert.Equal(3, calls);
    }

    [Fact]
    public void ExactStopAndErrorPreserveRecoveryAndNestedConsumer()
    {
        var stop = new PyStopIteration("pause");
        var failure = new PyValueError("broken");
        int n = 0;
        var flags = new Cursor(() => (++n) switch { 1 => throw stop, 2 => throw failure, _ => true });
        object cursor = New(new PyTuple([1L,2L,3L,4L]), flags);
        var identity = PyNativeFunctions.Create("identity", ["x"], [null], 1, values => values[0]);
        object map = PyOps.CallBuiltin("map", [identity, cursor], [], [])!;
        Assert.Same(stop, Assert.Throws<PyStopIteration>(() => Next(map)));
        Assert.Same(failure, Assert.Throws<PyValueError>(() => Next(map)));
        Assert.Equal(3L, Next(map));
        Assert.Equal(4L, Next(map));
        Assert.Equal("end", Next(map, "end"));
    }

    [Fact]
    public void ReentryKeepsOuterDatum()
    {
        int n = 0;
        object? cursor = null;
        var flags = new Cursor(() =>
        {
            if (++n == 1) Assert.Equal(2L, Next(cursor!));
            return true;
        });
        cursor = New(new PyTuple([1L,2L,3L]), flags);
        Assert.Equal(1L, Next(cursor));
        Assert.Equal(3L, Next(cursor));
        Assert.Equal("end", Next(cursor, "end"));
    }

    private sealed class Cursor(Func<object?> read) : IPyIterator
    {
        private object? current;
        public bool MoveNext() { current = read(); return true; }
        public object? Current() => current;
    }
}

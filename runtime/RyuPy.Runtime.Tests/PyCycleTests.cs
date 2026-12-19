// 原生 cycle 的延迟取值、对象身份、异常和源退休回归。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyCycleTests
{
    private static object? Export => PyItertools.CreateAttributes()["cycle"];

    private static PyToolIterator Create(object? source) =>
        Assert.IsAssignableFrom<PyToolIterator>(PyOps.CallValue(Export, [source], [], []));

    [Fact]
    public void ReplayKeepsReferencesAndNeverRestartsSource()
    {
        var source = new Source();
        var c = Create(source);
        Assert.Same(Export, c.GetAttr("__class__"));
        Assert.Equal(0, source.Calls);
        Assert.True(c.MoveNext());
        Assert.Same(source.Value, c.Current());
        Assert.Same(source.Error, Assert.Throws<PyValueError>(() => c.MoveNext()));
        Assert.True(c.MoveNext());
        Assert.Null(c.Current());
        for (int i = 0; i < 3; i++)
        {
            Assert.True(c.MoveNext());
            Assert.Same(source.Value, c.Current());
            Assert.True(c.MoveNext());
            Assert.Null(c.Current());
        }
        Assert.Equal(4, source.Calls);
    }

    [Fact]
    public void EmptySourcePermanentlyExhausts()
    {
        var c = Create(new PyTuple([]));
        Assert.False(c.MoveNext());
        Assert.False(c.MoveNext());
    }

    [Fact]
    public void ConstructorRejectsWrongSignature()
    {
        Assert.Equal("cycle expected 1 argument, got 0",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Export, [], [], [])).Message);
        Assert.Equal("cycle() takes no keyword arguments",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Export, [], ["iterable"], [new PyTuple([])])).Message);
    }

    private sealed class Source : IPyIterator
    {
        internal readonly object Value = new();
        internal readonly PyValueError Error = new("temporary");
        internal int Calls;

        public bool MoveNext() => ++Calls switch
        {
            1 or 3 => true,
            2 => throw Error,
            4 => false,
            _ => throw new System.InvalidOperationException("cycle read retired source"),
        };

        public object? Current() => Calls == 1 ? Value : null;
    }
}

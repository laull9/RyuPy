using System;
using System.Linq;
using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyRandomChoicesTests
{
    private static object New(long seed) => PyOps.CallValue(PyRandomModule.CreateAttributes()["Random"], [seed], [], [])!;
    private static object? Call(object random, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(random, name), args, [], []);
    private static PyList Choices(object random, object population, object k, object? weights = null, bool cumulative = false) =>
        Assert.IsType<PyList>(PyOps.CallValue(PyObject.GetAttr(random,"choices"), [population],
            ["k", cumulative ? "cum_weights" : "weights"], [k, weights]));

    [Fact]
    public void EqualAndWideIntegerWeightsKeepExactSeededDraws()
    {
        object r=New(42);
        Assert.Equal("[2, 1, 1, 1, 3, 3, 3, 1]",PyRepr.Str(Choices(r,new PyList([1L,2L,3L]),8L)));
        Assert.Equal(6107107737L,Call(r,"getrandbits",37L));
        r=New(42);
        BigInteger n=BigInteger.One<<53;
        var population=new PyTuple(["a","b","c"]);
        Assert.Equal("['b', 'a', 'a', 'a', 'c', 'c', 'c', 'a']",
            PyRepr.Str(Choices(r,population,8L,new PyList([n+1,n+3,n-1]))));
        Assert.Equal(6107107737L,Call(r,"getrandbits",37L));
    }

    [Fact]
    public void FloatAndCumulativeWeightsYieldExactOrderAndFreshReferences()
    {
        var population=new PyTuple(["a","b","c"]);
        object r=New(42);
        Assert.Equal("['c', 'a', 'b', 'b', 'c', 'c', 'c', 'a', 'c', 'a']",
            PyRepr.Str(Choices(r,population,10L,new PyList([0.1,0.2,0.7]))));
        Assert.Equal(31003814027L,Call(r,"getrandbits",37L));
        var marker=new PyList();
        var source=new PyList([marker,new PyList([2L]),marker]);
        r=New(17);
        var a=Choices(r,source,5L,new PyList([1L,1L,2L]),true);
        Assert.All(a.Items,item=>Assert.Same(marker,item));
        var b=Choices(r,source,5L,new PyTuple([1L,1L,2L]),true);
        Assert.NotSame(a,b);
        a.Append("changed");
        Assert.Equal(5,b.Count);
        Assert.Equal(3,source.Count);
    }

    [Fact]
    public void EmptyEqualDrawsButInvalidWeightsAndKDoNot()
    {
        object r=New(42);
        Assert.Throws<PyIndexError>(()=>Choices(r,new PyList(),1L));
        Assert.Equal(98891668177L,Call(r,"getrandbits",37L));
        r=New(42);
        Assert.Empty(Choices(r,new PyList(),0L).Items);
        Assert.Throws<PyValueError>(()=>Choices(r,new PyList([1L,2L]),3L,new PyList([0L,0L])));
        Assert.Throws<PyValueError>(()=>Choices(r,new PyList([1L,2L]),3L,new PyList([1e308,1e308])));
        Assert.Throws<PyTypeError>(()=>Choices(r,new PyList([1L,2L]),2.0));
        Assert.Throws<PyTypeError>(()=>Choices(r,new PyList([1L,2L]),3L,3L));
        Assert.Equal(15631219101L,Call(r,"getrandbits",37L));
    }
}

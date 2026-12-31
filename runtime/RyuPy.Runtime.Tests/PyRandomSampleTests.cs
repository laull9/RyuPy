using System;
using System.Linq;
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyRandomSampleTests
{
    private static object New(long seed) => PyOps.CallValue(PyRandomModule.CreateAttributes()["Random"], [seed], [], [])!;
    private static object? Call(object random, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(random, name), args, [], []);
    private static PyList Sample(object random, object population, object count) =>
        Assert.IsType<PyList>(Call(random, "sample", population, count));
    [Fact]
    public void PoolAndSparseBranchesPreserveDrawOrderAndConsumption()
    {
        foreach (long n in new[] {21L,22L})
        {
            object r=New(42);
            Assert.Equal("[20, 3, 0, 8, 7]", PyRepr.Str(Sample(r,new PyRange(0,n,1),5L)));
            Assert.Equal(18138552030L, Call(r,"getrandbits",37L));
        }
        object large=New(42);
        Assert.Equal("[123005401501, 811856239313, 267469214295, 151282538206, 114832269481, 814655221101, 600832336208, 648913461122]",
            PyRepr.Str(Sample(large,new PyRange(0,1000000000000L,1),8L)));
    }
    [Fact]
    public void CountsMapSampledPositionsAndPreserveState()
    {
        object r=New(42);
        var result=Assert.IsType<PyList>(PyOps.CallValue(PyObject.GetAttr(r,"sample"),
            [new PyList(["red","blue"]),5L],["counts"],[new PyTuple([4L,2L])]));
        Assert.Equal("['blue', 'red', 'blue', 'red', 'red']", PyRepr.Str(result));
        Assert.Equal(31116573584L, Call(r,"getrandbits",37L));
        r=New(42);
        var empty=Assert.IsType<PyList>(PyOps.CallValue(PyObject.GetAttr(r,"sample"),
            [new PyList(),0L],["counts"],[new PyList()]));
        Assert.Empty(empty.Items);
        Assert.Equal(15631219101L, Call(r,"getrandbits",37L));
    }
    [Fact]
    public void IdentityFreshnessAndErrorsDoNotMutateInput()
    {
        object r=New(42);
        var marker=new PyList();
        var source=new PyList([marker, new PyList([2L]), marker]);
        var result=Sample(r,source,3L);
        Assert.NotSame(source,result);
        Assert.Equal(2,result.Items.Count(x=>ReferenceEquals(x,marker)));
        result.Append("changed");
        Assert.Equal(3,source.Count);
        r=New(42);
        Assert.Throws<PyValueError>(()=>Sample(r,source,-1L));
        Assert.Throws<PyTypeError>(()=>Sample(r,source,2.0));
        Assert.Throws<PyTypeError>(()=>Sample(r,source,"2"));
        Assert.Equal(15631219101L, Call(r,"getrandbits",37L));
    }
}

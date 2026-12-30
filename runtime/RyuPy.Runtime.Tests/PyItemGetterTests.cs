using System;
using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyItemGetterTests
{
    private static object? Make(params object?[] keys) =>
        PyOps.CallValue(PyOperator.CreateAttributes()["itemgetter"], keys, [], []);

    [Fact]
    public void KeysAreCapturedWithoutConversionAndReadsStayOrdered()
    {
        var calls = new List<object?>();
        var first = new PyList([1L]);
        var last = new object();
        object?[] keys = [first, last, first];
        var get = Make(keys);
        keys[0] = "replacement";
        var cls = new PyClass("Probe");
        cls.SetAttr("__getitem__", PyNativeFunctions.Create("__getitem__", ["self", "key"], [null, null], 2,
            args => { calls.Add(args[1]); return args[1]; }));
        var obj = new PyInstance(cls);
        Assert.Empty(calls);
        var result = Assert.IsType<PyTuple>(PyOps.CallValue(get, [obj], [], []));
        Assert.Equal(3, calls.Count);
        Assert.Same(first, calls[0]);
        Assert.Same(last, calls[1]);
        Assert.Same(first, calls[2]);
        Assert.Same(first, result.Items[0]);
        Assert.Same(last, result.Items[1]);
        Assert.Same(first, result.Items[2]);
        Assert.Same(first, PyOps.CallValue(Make(first), [obj], [], []));
    }

    [Fact]
    public void FirstErrorStopsRemainingReadsAndReduceKeepsKeyIdentity()
    {
        var calls = new List<object?>();
        var failure = new PyValueError("sentinel");
        var cls = new PyClass("Probe");
        cls.SetAttr("__getitem__", PyNativeFunctions.Create("__getitem__", ["self", "key"], [null, null], 2,
            args => { calls.Add(args[1]); if (Equals(args[1], "fail")) throw failure; return args[1]; }));
        var obj = new PyInstance(cls);
        var get = Make("first", "fail", "never");
        Assert.Same(failure, Assert.Throws<PyValueError>(() => PyOps.CallValue(get, [obj], [], [])));
        Assert.Equal(new object?[] { "first", "fail" }, calls);
        var key = new PyList([1L]);
        var saved = Make(key);
        var reducer = PyObject.GetAttr(saved, "__reduce__");
        var reduced = Assert.IsType<PyTuple>(PyOps.CallValue(reducer, [], [], []));
        Assert.Same(PyOperator.CreateAttributes()["itemgetter"], reduced.Items[0]);
        Assert.Same(key, Assert.IsType<PyTuple>(reduced.Items[1]).Items[0]);
    }

    [Fact]
    public void BoundAndUnboundCallUseCanonicalGetterNotSameNameUserClass()
    {
        var type = PyOperator.CreateAttributes()["itemgetter"];
        var get = Make(1L);
        Assert.Same(type, PyObject.TypeOf(get));
        var data = new PyTuple([2L, 3L]);
        var bound = PyObject.GetAttr(get, "__call__");
        var unbound = PyObject.GetAttr(type, "__call__");
        Assert.Same(get, PyObject.GetAttr(bound, "__self__"));
        Assert.Equal(3L, PyOps.CallValue(bound, [data], [], []));
        Assert.Equal(3L, PyOps.CallValue(unbound, [get, data], [], []));
        var fake = new PyInstance(new PyClass("itemgetter"));
        Assert.NotSame(type, PyObject.TypeOf(fake));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(unbound, [fake, data], [], []));
    }
}

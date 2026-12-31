using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyUrlQueryListTests
{
    public PyUrlQueryListTests() { PySystem.Initialize("query-tests.py", []); PyNativeModules.Register(); }
    private static object? Call(string name, object?[] args, string[]? names = null, object?[]? values = null) =>
        PyOps.CallValue(PyModules.Import("urllib.parse").GetAttr(name), args, names ?? [], values ?? []);

    [Fact]
    public void OrderedPairsPreserveDuplicatesAndCanRoundtrip()
    {
        var result = Assert.IsType<PyList>(Call("parse_qsl", ["a=1&b=2&a=3&x=a+b"]));
        Assert.Equal(4, result.Items.Count);
        Assert.Equal(new object?[] { "a", "1" }, Assert.IsType<PyTuple>(result.Items[0]).Items);
        Assert.Equal(new object?[] { "b", "2" }, Assert.IsType<PyTuple>(result.Items[1]).Items);
        Assert.Equal(new object?[] { "a", "3" }, Assert.IsType<PyTuple>(result.Items[2]).Items);
        Assert.Equal("a=1&b=2&a=3&x=a+b", Call("urlencode", [result]));
        Assert.NotSame(result, Call("parse_qsl", ["a=1&b=2&a=3&x=a+b"]));
    }

    [Fact]
    public void EmptyAndLimitOrderingUsesUnboundedPrimitiveComparison()
    {
        Assert.Empty(Assert.IsType<PyList>(Call("parse_qsl", ["", false, true, "utf-8", "replace", -1L])).Items);
        Assert.Throws<PyValueError>(() => Call("parse_qsl", ["", false, false, "utf-8", "replace", null, ""]));
        Assert.Equal("Max number of fields exceeded", Assert.Throws<PyValueError>(() =>
            Call("parse_qsl", ["a&b=2", false, true, "utf-8", "replace", 1L])).PyMessage);
        Assert.Equal(2, Assert.IsType<PyList>(Call("parse_qsl", ["a=1&b=2"], ["max_num_fields"], [BigInteger.Pow(10,80)])).Items.Count);
        Assert.Throws<PyValueError>(() => Call("parse_qsl", ["a=1&b=2"], ["max_num_fields"], [1.5]));
        Assert.Equal(2, Assert.IsType<PyList>(Call("parse_qsl", ["a=1&b=2"], ["max_num_fields"], [2.5])).Items.Count);
        Assert.Throws<PyValueError>(() => Call("parse_qsl", ["a=1"], ["max_num_fields"], [-BigInteger.Pow(10,80)]));
    }

    [Fact]
    public void SeparatorsAndBlankFieldsRetainExactText()
    {
        var result = Assert.IsType<PyList>(Call("parse_qsl", ["a=%2B😀b=😀a=%G1"], ["separator","keep_blank_values"], ["😀",true]));
        Assert.Equal(3, result.Items.Count);
        Assert.Equal(new object?[] { "a", "+" }, Assert.IsType<PyTuple>(result.Items[0]).Items);
        Assert.Equal(new object?[] { "b", "" }, Assert.IsType<PyTuple>(result.Items[1]).Items);
        Assert.Equal(new object?[] { "a", "%G1" }, Assert.IsType<PyTuple>(result.Items[2]).Items);
        Assert.Equal("bad query field: ''", Assert.Throws<PyValueError>(() =>
            Call("parse_qsl", ["a=1&", false, true])).PyMessage);
    }

    [Fact]
    public void HeldLayoutsAreNotSilentlyCoerced()
    {
        Assert.Throws<PyNotImplementedError>(() => Call("parse_qsl", [new PyBytes([97])]));
        Assert.Throws<PyNotImplementedError>(() => Call("parse_qsl", ["a=1"], ["max_num_fields"], ["1"]));
        Assert.Throws<PyNotImplementedError>(() => Call("parse_qsl", ["a=\ud800"]));
        Assert.Throws<PyNotImplementedError>(() => Call("parse_qsl", ["a=1"], ["separator"], ["\udc00"]));
    }
}

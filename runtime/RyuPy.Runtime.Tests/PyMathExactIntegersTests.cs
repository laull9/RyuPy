// 精确math变参整数协议覆盖数值宽度及短路后的真实类型级回调。
using System;
using System.Collections.Generic;
using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyMathExactIntegersTests
{
    private static object? Invoke(object? function, params object?[] args) =>
        PyOps.CallValue(function, args, [], []);

    private static PyInstance Index(string name, Func<object?> get)
    {
        var cls = new PyClass(name);
        cls.SetAttr("__index__", PyNativeFunctions.Create("__index__", ["self"], [null], 1, _ => get()));
        return new PyInstance(cls);
    }

    [Fact]
    public void WideAndSignedValuesNeverNarrowOrUseFloat()
    {
        var math = PyMathModule.CreateAttributes();
        var g = math["gcd"];
        var l = math["lcm"];
        var wide = BigInteger.One << 100;
        Assert.Equal(0L, Invoke(g));
        Assert.Equal(1L, Invoke(l));
        Assert.Equal(12L, Invoke(g, -12L));
        Assert.Equal(12L, Invoke(l, -12L));
        Assert.Equal(0L, Invoke(g, 0L, 0L));
        Assert.Equal(0L, Invoke(l, 0L, 0L));
        Assert.Equal(1L, Invoke(g, true, false));
        Assert.Equal(0L, Invoke(l, true, false));
        Assert.Equal(BigInteger.One << 63, Invoke(g, long.MinValue, 0L));
        Assert.Equal(BigInteger.One << 63, Invoke(l, long.MinValue, 1L));
        Assert.Equal(wide * 3, Invoke(g, wide * 15, -wide * 21));
        Assert.Equal(wide * 105, Invoke(l, wide * 15, -wide * 21));
    }

    [Fact]
    public void AllIndexSlotsRunEvenAfterNumericShortCircuit()
    {
        var math = PyMathModule.CreateAttributes();
        var events = new List<string>();
        PyInstance Next(string label, long value) => Index("Number", () =>
        {
            events.Add(label);
            return value;
        });
        Assert.Equal(1L, Invoke(math["gcd"], Next("first", 1), Next("second", 0), Next("last", 7)));
        Assert.Equal(new[] { "first", "second", "last" }, events);
        events.Clear();
        Assert.Equal(0L, Invoke(math["lcm"], Next("first", 0), Next("second", 1), Next("last", 7)));
        Assert.Equal(new[] { "first", "second", "last" }, events);
    }

    [Fact]
    public void ErrorIdentityAndKeywordPrecedenceArePreserved()
    {
        var math = PyMathModule.CreateAttributes();
        var boom = new PyValueError("index failed");
        var calls = new List<string>();
        PyInstance First() => Index("First", () => { calls.Add("first"); return 1L; });
        var error = Index("Error", () => { calls.Add("error"); throw boom; });
        var last = Index("Last", () => { calls.Add("last"); return 8L; });
        foreach (string name in new[] { "gcd", "lcm" })
        {
            calls.Clear();
            Assert.Same(boom, Assert.Throws<PyValueError>(() => Invoke(math[name], First(), error, last)));
            Assert.Equal(new[] { "first", "error" }, calls);
            calls.Clear();
            var keyword = Assert.Throws<PyTypeError>(() =>
                PyOps.CallValue(math[name], [First()], ["invalid"], [1L]));
            Assert.Equal($"math.{name}() takes no keyword arguments", keyword.PyMessage);
            Assert.Empty(calls);
            var bad = Index("Bad", () => "invalid");
            Assert.Equal("__index__ returned non-int (type str)",
                Assert.Throws<PyTypeError>(() => Invoke(math[name], bad)).PyMessage);
            var intOnly = new PyClass("IntOnly");
            intOnly.SetAttr("__int__", PyNativeFunctions.Create("__int__", ["self"], [null], 1,
                _ => throw new Xunit.Sdk.XunitException("__int__ executed")));
            Assert.Equal("'IntOnly' object cannot be interpreted as an integer",
                Assert.Throws<PyTypeError>(() => Invoke(math[name], new PyInstance(intOnly))).PyMessage);
        }
    }
}

using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyUnittestNumericAssertionsTests
{
    private static object Case() => PyUnittest.TestCase.Invoke([], [], [])!;
    private static object? Call(object? target, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(target, name), args, [], []);

    [Fact]
    public void NormalPrecisionDeltaConflictAndSignedSpecials()
    {
        object test = Case();
        Assert.Same(PyNone.Instance, Call(test, "assertAlmostEqual", 1e-17, 0.0, 16L));
        Assert.Same(PyNone.Instance, Call(test, "assertNotAlmostEqual", 1e-17, 0.0, 17L));
        Assert.Same(PyNone.Instance, Call(test, "assertAlmostEqual", 1L, 1L, 7L, PyNone.Instance, 0.1));
        Assert.Equal("specify delta or places not both", Assert.Throws<PyTypeError>(() =>
            Call(test, "assertNotAlmostEqual", 1L, 1L, 7L, PyNone.Instance, 0.1)).Message);
        Assert.Same(PyNone.Instance, Call(test, "assertAlmostEqual", double.PositiveInfinity, double.PositiveInfinity));
        Assert.Equal("1 != 2 within 0.5 delta (1 difference) : detail", Assert.Throws<PyAssertionError>(() =>
            Call(test, "assertAlmostEqual", 1L, 2L, PyNone.Instance, "detail", 0.5)).Message);
        Assert.Equal("1 == 1 within 7 places", Assert.Throws<PyAssertionError>(() =>
            Call(test, "assertNotAlmostEqual", 1L, 1L)).Message);
    }

    [Fact]
    public void LongMessageIsARealAttributeAndReturnsActualFalseModeObject()
    {
        object test = Case();
        Assert.Equal(true, PyObject.GetAttr(PyUnittest.TestCase, "longMessage"));
        Assert.Equal(true, PyObject.GetAttr(test, "longMessage"));
        Assert.Equal("standard : ", Call(test, "_formatMessage", "", "standard"));
        Assert.Equal("standard : 42", Call(test, "_formatMessage", 42L, "standard"));
        var value = new PyList([1L]);
        PyObject.SetAttr(test, "longMessage", false);
        Assert.Same(value, Call(test, "_formatMessage", value, "standard"));
        Assert.Equal("standard", Call(test, "_formatMessage", "", "standard"));
        Assert.Equal("explicit", Assert.Throws<PyAssertionError>(() =>
            Call(test, "assertAlmostEqual", 1L, 2L, PyNone.Instance, "explicit")).Message);
        Assert.Throws<PyNotImplementedError>(() =>
            Call(test, "assertAlmostEqual", 1L, 2L, PyNone.Instance, value));
        // Pre-existing assertEqual continues its own established formatting.
        Assert.Equal("1 != 2 : explicit", Assert.Throws<PyAssertionError>(() =>
            Call(test, "assertEqual", 1L, 2L, "explicit")).Message);
    }

    [Fact]
    public void BoundFormatterIsOnlyCalledOnFailureAndPreservesCallbackException()
    {
        var cls = (PyClass)PyOps.MakeClass("AlmostFormatter", [PyUnittest.TestCase], PyNone.Instance);
        var error = new PyValueError("formatter sentinel");
        var events = new List<string>();
        cls.SetAttr("_formatMessage", PyNativeFunctions.Create("_formatMessage",
            ["self", "msg", "standardMsg"], [null, null, null], 3, a =>
            {
                events.Add((string)a[2]!);
                if (a[1] is string msg && msg == "raise") throw error;
                return "override";
            }));
        cls.SetAttr("failureException", PyType.Get("ValueError"));
        object test = cls.Invoke([], [], [])!;
        Assert.Same(PyNone.Instance, Call(test, "assertAlmostEqual", 1L, 1L));
        Assert.Same(PyNone.Instance, Call(test, "assertNotAlmostEqual", 1L, 2L));
        Assert.Empty(events);
        Assert.Equal("override", Assert.Throws<PyValueError>(() =>
            Call(test, "assertAlmostEqual", 1L, 2L)).Message);
        Assert.Equal(new[] { "1 != 2 within 7 places (1 difference)" }, events);
        Assert.Same(error, Assert.Throws<PyValueError>(() =>
            Call(test, "assertNotAlmostEqual", 1L, 1L, PyNone.Instance, "raise")));
        Assert.Equal("1 == 1 within 7 places", events[1]);
    }

    [Fact]
    public void NumericCallbacksFollowExpressionOrderAndConflictShortCircuit()
    {
        var events = new List<string>();
        var magnitude = (PyClass)PyOps.MakeClass("AlmostMagnitude", [], PyNone.Instance);
        magnitude.SetAttr("__abs__", PyNativeFunctions.Create("__abs__", ["self"], [null], 1, _ =>
        { events.Add("abs"); return 0.25; }));
        var number = (PyClass)PyOps.MakeClass("AlmostOperand", [], PyNone.Instance);
        number.SetAttr("__eq__", PyNativeFunctions.Create("__eq__", ["self", "other"], [null, null], 2, _ =>
        { events.Add("eq"); return false; }));
        number.SetAttr("__sub__", PyNativeFunctions.Create("__sub__", ["self", "other"], [null, null], 2, _ =>
        { events.Add("sub"); return magnitude.Invoke([], [], []); }));
        object test = Case(), operand = number.Invoke([], [], [])!;
        Assert.Same(PyNone.Instance, Call(test, "assertAlmostEqual", operand, 1L, PyNone.Instance, PyNone.Instance, 0.5));
        Assert.Equal(new[] { "eq", "sub", "abs" }, events);
        events.Clear();
        Assert.Same(PyNone.Instance, Call(test, "assertNotAlmostEqual", operand, 1L, PyNone.Instance, PyNone.Instance, 0.1));
        Assert.Equal(new[] { "sub", "abs", "eq" }, events);
        events.Clear();
        Assert.Throws<PyTypeError>(() => Call(test, "assertNotAlmostEqual", operand, 1L, 2L, PyNone.Instance, 0.1));
        Assert.Empty(events);
    }
}

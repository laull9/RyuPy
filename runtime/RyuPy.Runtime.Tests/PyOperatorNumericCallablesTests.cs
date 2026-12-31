using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyOperatorNumericCallablesTests
{
    private static readonly string[] Names =
        ["sub","mul","truediv","floordiv","mod","pow","lshift","rshift","matmul",
         "isub","imul","itruediv","ifloordiv","imod","ipow","ilshift","irshift","imatmul",
         "neg","invert","inv","abs"];
    private static object? Call(string name, params object?[] args) =>
        PyOps.CallValue(PyOperator.CreateAttributes()[name], args, [], []);

    [Fact]
    public void SupportedFunctionsHaveCanonicalAliasIdentity()
    {
        var attributes = PyOperator.CreateAttributes();
        foreach (string name in Names)
            Assert.Same(attributes[name], attributes["__" + name + "__"]);
        Assert.NotSame(attributes["invert"], attributes["inv"]);
        foreach (var (name, alias) in new[] {
            ("and_", "__and__"), ("or_", "__or__"), ("xor", "__xor__"),
            ("iand", "__iand__"), ("ior", "__ior__"), ("ixor", "__ixor__"), ("pos", "__pos__")
        })
            Assert.Same(attributes[name], attributes[alias]);
    }

    [Fact]
    public void ScalarOperationsConsumeExistingLanguageProtocol()
    {
        Assert.Equal(4L, Call("sub", 7L, 3L));
        Assert.Equal(21L, Call("mul", 7L, 3L));
        Assert.Equal(3.5, Call("truediv", 7L, 2L));
        Assert.Equal(-3L, Call("floordiv", -7L, 3L));
        Assert.Equal(2L, Call("mod", -7L, 3L));
        Assert.Equal(1024L, Call("pow", 2L, 10L));
        Assert.Equal(96L, Call("lshift", 3L, 5L));
        Assert.Equal(-8L, Call("rshift", -32L, 2L));
        Assert.Equal(-8L, Call("invert", 7L));
        Assert.Equal(3L, Call("abs", -3L));
        Assert.Equal(3L, Call("neg", -3L));
        Assert.Throws<PyZeroDivisionError>(() => Call("mod", 1L, 0L));
        Assert.Throws<PyNotImplementedError>(() => Call("mul", new PyList([1L]), 2L));
        Assert.Throws<PyNotImplementedError>(() => Call("mul", "x", 2L));
    }

    [Fact]
    public void LocalCArityAndKeywordErrorsAreExact()
    {
        var attributes = PyOperator.CreateAttributes();
        foreach (string name in new[] { "mul", "isub", "matmul" })
        {
            Assert.Equal($"{name} expected 2 arguments, got 0", Assert.Throws<PyTypeError>(() => Call(name)).PyMessage);
            Assert.Equal($"{name} expected 2 arguments, got 3", Assert.Throws<PyTypeError>(() => Call(name,1L,2L,3L)).PyMessage);
            Assert.Equal($"_operator.{name}() takes no keyword arguments", Assert.Throws<PyTypeError>(() =>
                PyOps.CallValue(attributes[name], [], ["a","b"], [1L,2L])).PyMessage);
        }
        foreach (string name in new[] { "neg", "abs" })
        {
            Assert.Equal($"_operator.{name}() takes exactly one argument (0 given)", Assert.Throws<PyTypeError>(() => Call(name)).PyMessage);
            Assert.Equal($"_operator.{name}() takes exactly one argument (3 given)", Assert.Throws<PyTypeError>(() => Call(name,1L,2L,3L)).PyMessage);
            Assert.Equal($"_operator.{name}() takes no keyword arguments", Assert.Throws<PyTypeError>(() =>
                PyOps.CallValue(attributes[name], [], ["a","b"], [1L,2L])).PyMessage);
        }
    }

    [Fact]
    public void BoolBitwiseAndUnaryPositiveUseCorrectedNativeResults()
    {
        foreach (string name in new[] {"and_", "iand"})
        {
            Assert.Same(PyOps.TrueObject, Call(name, true, true));
            Assert.Same(PyOps.FalseObject, Call(name, true, false));
            Assert.IsType<long>(Call(name, true, 6L));
        }
        foreach (string name in new[] {"or_", "ior"})
        {
            Assert.Same(PyOps.TrueObject, Call(name, false, true));
            Assert.Same(PyOps.FalseObject, Call(name, false, false));
        }
        foreach (string name in new[] {"xor", "ixor"})
        {
            Assert.Same(PyOps.FalseObject, Call(name, true, true));
            Assert.Same(PyOps.TrueObject, Call(name, true, false));
        }
        Assert.IsType<long>(Call("pos", true));
        Assert.Equal(1L, Call("pos", true));
        object value = 3.25;
        Assert.Same(value, Call("pos", value));
        Assert.Throws<PyNotImplementedError>(() => Call("or_", new PyList(), new PyList()));
    }

    [Fact]
    public void NewCPositionalSignaturesKeepCanonicalNames()
    {
        var attributes = PyOperator.CreateAttributes();
        foreach (string name in new[] {"and_","or_","xor","iand","ior","ixor"})
        {
            Assert.Equal($"{name} expected 2 arguments, got 0", Assert.Throws<PyTypeError>(() => Call(name)).PyMessage);
            Assert.Equal($"{name} expected 2 arguments, got 3", Assert.Throws<PyTypeError>(() => Call(name,1L,2L,3L)).PyMessage);
            Assert.Equal($"_operator.{name}() takes no keyword arguments", Assert.Throws<PyTypeError>(() =>
                PyOps.CallValue(attributes[name], [], ["a","b"], [1L,2L])).PyMessage);
        }
        Assert.Equal("_operator.pos() takes exactly one argument (0 given)", Assert.Throws<PyTypeError>(() => Call("pos")).PyMessage);
        Assert.Equal("_operator.pos() takes exactly one argument (3 given)", Assert.Throws<PyTypeError>(() => Call("pos",1L,2L,3L)).PyMessage);
        Assert.Equal("_operator.pos() takes no keyword arguments", Assert.Throws<PyTypeError>(() =>
            PyOps.CallValue(attributes["pos"], [], ["a","b"], [1L,2L])).PyMessage);
    }
}

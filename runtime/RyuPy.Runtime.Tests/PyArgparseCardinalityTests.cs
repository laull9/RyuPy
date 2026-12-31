using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyArgparseCardinalityTests
{
    private static object Parser() => PyOps.CallValue(PyArgparse.CreateAttributes()["ArgumentParser"], [], ["prog"], ["fixture"])!;
    private static object? Call(object target, string name, object?[] args, string[]? keys = null, object?[]? values = null) =>
        PyOps.CallValue(PyObject.GetAttr(target, name), args, keys ?? [], values ?? []);

    [Fact]
    public void PositionalAllocationReservesLaterRequiredValues()
    {
        var parser = Parser();
        var action = Call(parser, "add_argument", ["foo"], ["nargs"], ["*"]);
        Call(parser, "add_argument", ["bar"]);
        Assert.Equal("*", PyObject.GetAttr(action, "nargs"));
        Assert.Equal(false, PyObject.GetAttr(action, "required"));
        var result = Call(parser, "parse_args", [new PyList(["a", "b", "c"])])!;
        Assert.Equal("['a', 'b']", PyRepr.Repr(PyObject.GetAttr(result, "foo")));
        Assert.Equal("c", PyObject.GetAttr(result, "bar"));
        Assert.Equal("usage: fixture [-h] [foo ...] bar\n", Call(parser, "format_usage", []));
        result = Call(parser, "parse_args", [new PyList(["a"])])!;
        Assert.Equal("[]", PyRepr.Repr(PyObject.GetAttr(result, "foo")));
        Assert.Equal("a", PyObject.GetAttr(result, "bar"));
    }

    [Fact]
    public void SplitOptionalAndSeparatorKeepTheActualNamespace()
    {
        var parser = Parser();
        Call(parser, "add_argument", ["-x", "--xvalue"]);
        Call(parser, "add_argument", ["foo"]);
        Call(parser, "add_argument", ["bar"], ["nargs"], ["*"]);
        var supplied = new PyArgparseNamespace();
        supplied.SetAttr("marker", 7L);
        var result = Call(parser, "parse_args", [new PyList(["a", "-x", "X", "b"]), supplied])!;
        Assert.Same(supplied, result);
        Assert.Equal("a", supplied.GetAttr("foo"));
        Assert.Equal("['b']", PyRepr.Repr(supplied.GetAttr("bar")));
        Assert.Equal("X", supplied.GetAttr("xvalue"));
        Assert.Equal(7L, supplied.GetAttr("marker"));
        result = Call(parser, "parse_args", [new PyList(["a", "--", "-x", "X"])])!;
        Assert.Equal("['-x', 'X']", PyRepr.Repr(PyObject.GetAttr(result, "bar")));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(result, "xvalue"));
    }

    [Fact]
    public void DefaultsAndUnsupportedConvertersRemainDistinct()
    {
        var parser = Parser();
        Call(parser, "add_argument", ["foo"], ["nargs", "type", "default"], ["?", PyType.Get("int"), "42"]);
        var result = Call(parser, "parse_args", [new PyList()])!;
        Assert.Equal(42L, PyObject.GetAttr(result, "foo"));
        var other = Parser();
        Call(other, "add_argument", ["foo"], ["nargs", "default"], ["*", "bar"]);
        result = Call(other, "parse_args", [new PyList()])!;
        Assert.Equal("bar", PyObject.GetAttr(result, "foo"));
        int calls = 0;
        var custom = PyNativeFunctions.Create("custom", ["value"], [null], 1, args => { calls++; return args[0]; });
        Assert.Throws<PyNotImplementedError>(() =>
            Call(other, "add_argument", ["--custom"], ["type"], [custom]));
        Assert.Throws<PyNotImplementedError>(() => Call(other, "add_argument", ["--many"], ["nargs"], ["+"]));
        Assert.Equal(0, calls);
    }
}

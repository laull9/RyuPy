// inspect.cleandoc：仅最初的 expandtabs 和 split 捕获 UnicodeError。
using System;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyInspectCleanDocTests
{
    private static object Function => PyInspectModule.Export("cleandoc");
    private static object? Clean(object? doc) => PyOps.CallValue(Function, [doc], [], []);

    [Theory]
    [InlineData("", "")]
    [InlineData(" \t\n  \n   ", "  \n   ")]
    [InlineData(" \t X  \n\tfirst\n\t  later \n\t\n", "X  \nfirst\n  later ")]
    [InlineData("  A\r\n   B\r\n\t  C\r\n", "A\r\nB\r\n       C\r")]
    [InlineData("\n\n\u001c　x\n\u00a0  y\n      ", "x\n y\n    ")]
    [InlineData("\n\t🦆\tZ\n\t字\tW", "🦆       Z\n字       W")]
    [InlineData("  foo\n \n    bar\n  ", "foo\n\nbar")]
    [InlineData("Show this message and exit.", "Show this message and exit.")]
    public void Whitespace(string input, string output) => Assert.Equal(output, Clean(input));

    [Fact]
    public void Binding()
    {
        Assert.Equal("word", PyOps.CallValue(Function, [], ["doc"], ["  word"]));
        Assert.Equal("cleandoc() missing 1 required positional argument: 'doc'",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Function, [], [], [])).PyMessage);
        Assert.Equal("cleandoc() takes 1 positional argument but 2 were given",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Function, ["a", "b"], [], [])).PyMessage);
        Assert.Equal("cleandoc() got multiple values for argument 'doc'",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Function, ["a"], ["doc"], ["b"])).PyMessage);
        Assert.Equal("cleandoc() got an unexpected keyword argument 'foo'",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Function, [], ["foo"], ["b"])).PyMessage);
        Assert.Equal("'NoneType' object has no attribute 'expandtabs'",
            Assert.Throws<PyAttributeError>(() => Clean(PyNone.Instance)).PyMessage);
    }

    private static (PyClass, object?) Subclass(string method, Func<object?[], object?> callback)
    {
        var cls = (PyClass)PyOps.MakeClass("Label", [PyType.Get("str")], null);
        cls.SetAttr(method, PyNativeFunctions.CreateVariadic(method, callback));
        PyOps.FinalizeOrdinaryClass(cls);
        return (cls, cls.Invoke(["untouched"], [], []));
    }

    [Fact]
    public void CallsRealOverridesAndMutatesReturnedLines()
    {
        var lines = new PyList();
        lines.Append(" header"); lines.Append("  line"); lines.Append("");
        var (_, expanded) = Subclass("split", args =>
        {
            Assert.Equal(2, args.Length); Assert.Equal("\n", args[1]); return lines;
        });
        var (_, doc) = Subclass("expandtabs", args => { Assert.Single(args); return expanded; });
        Assert.Equal("header\nline", Clean(doc));
        Assert.Equal(2, lines.Count);
        Assert.Equal("line", PyOps.GetItem(lines, 1L));
    }

    [Fact]
    public void ExceptionRegion()
    {
        var error = new PyUnicodeError("stop");
        var (cls, doc) = Subclass("expandtabs", _ => throw error);
        Assert.Same(PyNone.Instance, Clean(doc));
        var (_, split) = Subclass("split", _ => throw error);
        cls.SetAttr("expandtabs", PyNativeFunctions.CreateVariadic("expandtabs", _ => split));
        Assert.Same(PyNone.Instance, Clean(doc));
        var (_, line) = Subclass("lstrip", _ => throw error);
        var lines = new PyList(); lines.Append("head"); lines.Append(line);
        var (_, next) = Subclass("split", _ => lines);
        cls.SetAttr("expandtabs", PyNativeFunctions.CreateVariadic("expandtabs", _ => next));
        Assert.Same(error, Assert.Throws<PyUnicodeError>(() => Clean(doc)));
        var other = new PyValueError("not Unicode");
        cls.SetAttr("expandtabs", PyNativeFunctions.CreateVariadic("expandtabs", _ => throw other));
        Assert.Same(other, Assert.Throws<PyValueError>(() => Clean(doc)));
    }

    [Fact]
    public void TabColumnsRespectSeparateSurrogates()
    {
        string split = PyUnicodePoints.FromPoints("\0\ud801\0\udc00\0\t\0x");
        string output = Assert.IsType<string>(Clean(split));
        Assert.Equal("\ud801\udc00      x", output);
        Assert.Equal(9L, PyOps.Len(output));
        Assert.Equal("\ud801\udc00       x", Clean("𐐀\tx"));
    }
}

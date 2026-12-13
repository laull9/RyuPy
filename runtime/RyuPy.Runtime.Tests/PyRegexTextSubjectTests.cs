// 原生 str 子类做正则 subject：分离载体与匹配对象，验证不扩展模式缓存及布局边界。
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyRegexTextSubjectTests
{
    private static PyClass Make() => (PyClass)PyOps.MakeClass("Label", [PyType.Get("str")], null);
    private static PyInstance Label(string value)
    {
        var cls = Make();
        PyOps.FinalizeOrdinaryClass(cls);
        return Assert.IsAssignableFrom<PyInstance>(cls.Invoke([value], [], []));
    }
    private static object? Call(PyNativeObject receiver, string name, params object?[] args) =>
        PyOps.CallValue(receiver.GetAttr(name), args, [], []);

    [Fact]
    public void LimitedRegionRetainsOriginalSubjectNotTruncatedHostString()
    {
        var input = Label("x😀-y");
        var pattern = PyRegex.Compile("(😀)");
        var match = Assert.IsType<PyRegexMatch>(Call(pattern, "search", input, 1L, 2L));
        Assert.Same(input, match.GetAttr("string"));
        Assert.Equal("(1, 2)", PyRepr.Repr(Call(match, "span", 1L)));
        Assert.Equal("😀", Assert.IsType<string>(Call(match, "group", 1L)));
        var saved = new List<object?>();
        var callback = PyNativeFunctions.CreateVariadic("replace", args =>
        {
            saved.Add(Assert.IsType<PyRegexMatch>(args[0]).GetAttr("string"));
            return "/";
        });
        Assert.Equal("x/-y", Call(pattern, "sub", callback, input));
        Assert.Same(input, Assert.Single(saved));
        Assert.Throws<PyTypeError>(() => PyRegex.Compile(input));
        Assert.Throws<PyTypeError>(() => Call(pattern, "sub", input, "😀"));
    }

    [Fact]
    public void SplitSurrogateMetadataIsNeverCollapsedIntoAScalar()
    {
        string independent = PyOps.UnicodeFromCodePoints("\0\ud800\0\udc00");
        var input = Label(independent);
        var pattern = PyRegex.Compile(".");
        Assert.Throws<PyNotImplementedError>(() => Call(pattern, "search", input));
        Assert.Throws<PyNotImplementedError>(() => Call(pattern, "split", input));
        Assert.Throws<PyNotImplementedError>(() => Call(pattern, "sub", "?", input));
        Assert.Equal("['𐀀']", PyRepr.Repr(Call(pattern, "findall", Label("𐀀"))));
    }

    [Fact]
    public void BackreferenceUsesOnlyClassesWhoseGetItemCannotBeRebound()
    {
        var parent = Make();
        PyOps.FinalizeOrdinaryClass(parent);
        var child = (PyClass)PyOps.MakeClass("Derived", [parent], null);
        PyOps.FinalizeOrdinaryClass(child);
        var input = child.Invoke(["abc"], [], []);
        var hook = PyNativeFunctions.CreateVariadic("item", _ => throw new InvalidOperationException());
        Assert.Throws<PyNotImplementedError>(() => parent.SetAttr("__getitem__", hook));
        Assert.Throws<PyNotImplementedError>(() => child.SetAttr("__getitem__", hook));
        Assert.Equal("[a]bc", Call(PyRegex.Compile("(a)"), "sub", @"[\1]", input));
    }
}

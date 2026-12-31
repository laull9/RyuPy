using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyUrlReconstructionTests
{
    public PyUrlReconstructionTests() { PySystem.Initialize("url-reconstruction-tests.py", []); PyNativeModules.Register(); }
    private static object? Call(string name, object? value) =>
        PyOps.CallValue(PyModules.Import("urllib.parse").GetAttr(name), [value], [], []);

    [Fact]
    public void ReconstructionUsesDistinctAuthorityBranchesAndRecognizedSchemes()
    {
        Assert.Equal("http:path", Call("urlunsplit", new PyTuple(["http", "", "path", "", ""])));
        Assert.Equal("http:///path", Call("urlunsplit", new PyTuple(["http", "", "/path", "", ""])));
        Assert.Equal("http:////path", Call("urlunsplit", new PyTuple(["http", "", "//path", "", ""])));
        Assert.Equal("////path", Call("urlunsplit", new PyTuple(["", "", "//path", "", ""])));
        Assert.Equal("//host/path?x=1#f", Call("urlunsplit", new PyList(["", "host", "path", "x=1", "f"])));
        Assert.Equal("mms://", Call("urlunsplit", new PyTuple(["mms", "", "", "", ""])));
        Assert.Equal("itms-services:///p", Call("urlunsplit", new PyTuple(["itms-services", "", "/p", "", ""])));
        Assert.Equal("rtsps://", Call("urlunsplit", new PyTuple(["rtsps", "", "", "", ""])));
    }

    [Fact]
    public void ParsedParametersAndLiteralScalarsAreNotNormalized()
    {
        Assert.Equal("http:a;p", Call("urlunparse", new PyTuple(["http", "", "a", "p", "", ""])));
        Assert.Equal("x://域/路;😀;值?甲=乙#片", Call("urlunparse", new PyList(["x", "域", "路", "😀;值", "甲=乙", "片"])));
        Assert.Equal("x://User:pw@[unclosed/a/../b?x=?##f?#",
            Call("urlunsplit", new PyTuple(["x", "User:pw@[unclosed", "a/../b", "x=?#", "f?#"])));
        Assert.Equal("x://host/a\0b?x=\0#f", Call("urlunsplit", new PyTuple(["x", "host", "/a\0b", "x=\0", "f"])));
        var split = Call("urlsplit", "https://host/a?x=1#f");
        var parsed = Call("urlparse", "https://host/a;p?x=1#f");
        Assert.Equal("https://host/a?x=1#f", Call("urlunsplit", split));
        Assert.Equal("https://host/a;p?x=1#f", Call("urlunparse", parsed));
    }

    [Fact]
    public void NoAdditionsPreserveDynamicPathObject()
    {
        string path = new string(new[] { 'p', 'a', 't', 'h' });
        var list = new PyList(["", "", path, "", ""]);
        Assert.Same(path, Call("urlunsplit", list));
        Assert.Same(path, list.GetItem(2L));
        Assert.Same(path, Call("urlunparse", new PyTuple(["", "", path, "", "", ""])));
        Assert.NotSame(path, Call("urlunsplit", new PyTuple(["", "", path, "q", ""])));
    }

    [Fact]
    public void ShapeErrorsIncludeCoercionFunctionAndHoldUnsupportedLayouts()
    {
        Assert.Equal("tuple index out of range", Assert.Throws<PyIndexError>(() =>
            Call("urlunsplit", new PyList())).PyMessage);
        Assert.Equal("not enough values to unpack (expected 6, got 2)", Assert.Throws<PyValueError>(() =>
            Call("urlunsplit", new PyTuple(["x"]))).PyMessage);
        Assert.Equal("too many values to unpack (expected 7)", Assert.Throws<PyValueError>(() =>
            Call("urlunparse", new PyTuple(["x", "x", "x", "x", "x", "x", "x"]))).PyMessage);
        Assert.Throws<PyNotImplementedError>(() => Call("urlunsplit", new PyTuple(["", "", new PyBytes([97]), "", ""])));
        Assert.Throws<PyNotImplementedError>(() => Call("urlunsplit", new PyTuple(["", "", "\ud800", "", ""])));
    }
}

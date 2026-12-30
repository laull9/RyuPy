using System;
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyPathRelativePredicateTests
{
    private static object? Invoke(PyPath path, object? other) =>
        PyOps.CallValue(PyObject.GetAttr(path, "is_relative_to"), [other], [], []);

    [Fact]
    public void PosixLexicalAnchorAndComponentsOnly()
    {
        if (OperatingSystem.IsWindows())
        {
            Assert.Throws<PyNotImplementedError>(() => Invoke(new PyPath("a"), "a"));
            return;
        }
        Assert.Equal(true, Invoke(new PyPath("a/../b"), "a"));
        Assert.Equal(false, Invoke(new PyPath("a/../b"), "b"));
        Assert.Equal(true, Invoke(new PyPath("/a/b"), new PyPath("/a")));
        Assert.Equal(false, Invoke(new PyPath("/a/bc"), "/a/b"));
        Assert.Equal(false, Invoke(new PyPath("//a"), "/"));
        Assert.Equal(true, Invoke(new PyPath("//a"), "//"));
        Assert.Equal(false, Invoke(new PyPath("/a"), "."));
        Assert.Equal(true, Invoke(new PyPath("a/b"), ""));
        Assert.Equal(false, Invoke(new PyPath("中/e\u0301"), "中/é"));
    }

    [Fact]
    public void PosixOnlyAdmitsExactNativeArgumentsAndPositionalShape()
    {
        var path = new PyPath("a/b");
        var callable = PyObject.GetAttr(path, "is_relative_to");
        Assert.Throws<PyNotImplementedError>(() => Invoke(path, new object()));
        Assert.Throws<PyNotImplementedError>(() => Invoke(path, 1L));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(callable, [], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(callable, ["a", "b"], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(callable, [], ["other"], ["a"]));
    }
}

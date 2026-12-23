// Windows词法lower的独立数据语义，不依赖实际路径或当前宿主文件系统。
using System;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyWindowsPathLowerTests
{
    [Theory]
    [InlineData("", "")]
    [InlineData("C:/X/A.txt", "c:/x/a.txt")]
    [InlineData("\u0130", "i\u0307")]
    [InlineData("\u03C3", "\u03C3")]
    [InlineData("\u03C2", "\u03C2")]
    [InlineData("A\u03A3", "a\u03C2")]
    [InlineData("A\u03A3.txt", "a\u03C3.txt")]
    [InlineData("A\u03A3\u0301", "a\u03C2\u0301")]
    [InlineData("A\u03A3\u0301B", "a\u03C3\u0301b")]
    [InlineData("\u0345\u03A3", "\u0345\u03C3")]
    [InlineData("A\u0345\u03A3", "a\u0345\u03C2")]
    [InlineData("\u212A", "k")]
    [InlineData("\u00DF", "\u00DF")]
    [InlineData("\U00010400", "\U00010428")]
    [InlineData("\U00010570", "\U00010597")] // Unicode14新增字母，固定UCD15语义。
    public void LowercasesRatherThanFullCaseFolding(string original, string expected) =>
        Assert.Equal(expected, PyWindowsPathLower.Key(original));

    [Fact]
    public void UnpairedAndIndependentlyMarkedSurrogatesDoNotBecomeReplacementOrScalar()
    {
        Assert.Equal("\uD800a", PyWindowsPathLower.Key("\uD800A"));
        string input = PyUnicodePoints.FromPoints("\0\uD801\0\uDC00\0A");
        string result = PyWindowsPathLower.Key(input);
        Assert.Equal("\0\uD801\0\uDC00\0a", PyUnicodePoints.Points(result));
        Assert.False(PyUnicodePoints.Equal(result, "\U00010428a"));
    }

    [Theory]
    [InlineData("C:/x/\u0130.txt", "c:/X/i\u0307.txt", true)]
    [InlineData("C:/x/\u03C3.txt", "c:/X/\u03C2.txt", false)]
    [InlineData("C:/x/A", "c:/X/a", true)]
    [InlineData("C:/x/\u00DF", "c:/X/SS", false)]
    [InlineData("C:/x/\u00C5", "c:/X/A\u030A", false)]
    [InlineData("C:/x/\U00010400", "c:/X/\U00010428", true)]
    public void WindowsEqualityHashShareKeyWithoutChangingSpelling(string left, string right, bool same)
    {
        if (!OperatingSystem.IsWindows()) return;
        var a = new PyPath(left);
        var b = new PyPath(right);
        string aValue = a.Value, bValue = b.Value;
        Assert.Equal(same, PyOps.CallValue(a.GetAttr("__eq__"), [b], [], []));
        Assert.Equal(same, PyOps.CallValue(b.GetAttr("__eq__"), [a], [], []));
        if (same) Assert.Equal(PyOps.CallValue(a.GetAttr("__hash__"), [], [], []),
            PyOps.CallValue(b.GetAttr("__hash__"), [], [], []));
        Assert.Equal(aValue, a.Value);
        Assert.Equal(bValue, b.Value);
    }
}

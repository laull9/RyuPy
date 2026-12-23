// 只测试普通驱动器/UNC词法，不连接共享；资源实际读写由独占临时目录和 OneFile 回归覆盖。
using System;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPathWindowsLexicalTests
{
    private static object? Call(PyPath p, string name, params object?[] args) =>
        PyOps.CallValue(p.GetAttr(name), args, [], []);

    [Theory]
    [InlineData("", ".", "", "", "", ".", false)]
    [InlineData("C:", "C:", "C:", "", "", "C:", false)]
    [InlineData(@"C:one", @"C:one", "C:", "", "one", "C:", false)]
    [InlineData(@"C:/a//./b/../f.txt/", @"C:\a\b\..\f.txt", "C:", @"\", "f.txt", @"C:\a\b\..", true)]
    [InlineData(@"/folder", @"\folder", "", @"\", "folder", @"\", false)]
    [InlineData(@"//server/share", @"\\server\share\", @"\\server\share", @"\", "", @"\\server\share\", true)]
    [InlineData(@"//server/share/file", @"\\server\share\file", @"\\server\share", @"\", "file", @"\\server\share\", true)]
    public void CommonAnchors(string input, string value, string drive, string root, string name, string parent, bool absolute)
    {
        if (!OperatingSystem.IsWindows()) return;
        var p = new PyPath(input);
        Assert.Equal(value, p.Value); Assert.Equal(drive, p.GetAttr("drive")); Assert.Equal(root, p.GetAttr("root"));
        Assert.Equal(name, p.GetAttr("name")); Assert.Equal(parent, Assert.IsType<PyPath>(p.GetAttr("parent")).Value);
        Assert.Equal(absolute, Call(p, "is_absolute"));
    }

    [Fact]
    public void ConcreteTypeAndUnsupportedNamespaceRemainDistinct()
    {
        if (!OperatingSystem.IsWindows()) return;
        var types = PyPaths.CreateAttributes();
        var p = Assert.IsType<PyPath>(Assert.IsType<PyNativeType>(types["Path"]).Invoke(["C:/dir"], [], []));
        Assert.Same(types["WindowsPath"], PyObject.TypeOf(p));
        Assert.True(Assert.IsType<PyNativeType>(types["WindowsPath"]).Accepts(p));
        Assert.Throws<PyNotImplementedError>(() => Assert.IsType<PyNativeType>(types["PosixPath"]).Invoke([], [], []));
        Assert.Throws<PyNotImplementedError>(() => new PyPath(@"\\?\C:\path"));
        Assert.Throws<PyNotImplementedError>(() => new PyPath(@"\\.\device"));
        Assert.Throws<PyNotImplementedError>(() => new PyPath(@"\\server"));
        Assert.Throws<PyTypeError>(() => Call(p, "joinpath", 4L));
    }
}

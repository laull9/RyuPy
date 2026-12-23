// 标识符判定必须读取 Python 码点；覆盖快速调用、保存方法、预绑定和根描述符。
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyIdentifierTests
{
    private const string Name = "isidentifier";
    private static object Root => PyObject.GetAttr(PyType.Get("str"), Name)!;

    [Theory]
    [InlineData("", false)]
    [InlineData("_", true)]
    [InlineData("class", true)]
    [InlineData("7a", false)]
    [InlineData("--count", false)]
    [InlineData("--help", false)]
    [InlineData("a\0", false)]
    [InlineData("你好9", true)]
    [InlineData("a\u0301", true)]
    [InlineData("\u0301a", false)]
    [InlineData("a·b", true)]
    [InlineData("℘", true)]
    [InlineData("²", false)]
    [InlineData("a²", false)]
    [InlineData("a\u200d", false)]
    [InlineData("𐐀𐐀", true)]
    [InlineData("\u0870", true)]
    [InlineData("_\u0898", true)]
    [InlineData("\U00011f02", true)]
    [InlineData("\U0002ebf0", false)]
    public void Routes(string text, bool expected)
    {
        Assert.Equal(expected, PyOps.CallMethod(text, Name, [], [], []));
        Assert.Equal(expected, PyOps.CallValue(PyObject.GetAttr(text, Name), [], [], []));
        Assert.Equal(expected, PyOps.CallValue(PyOps.PrepareMethod(text, Name), [], [], []));
        Assert.Equal(expected, PyOps.CallValue(Root, [text], [], []));
    }

    [Fact]
    public void SurrogatesDoNotAcquireIdentifierStatusByPairing()
    {
        Routes("\ud801", false);
        Routes("a\udc00", false);
        string split = PyUnicodePoints.FromPoints("\0\ud801\0\udc00");
        Assert.Equal("𐐀", split);
        Routes(split, false);
        Routes("𐐀", true);
    }

    [Fact]
    public void SavedReceiverAndRootDoNotRedispatchLateOverride()
    {
        var cls = (PyClass)PyOps.MakeClass("Label", [PyType.Get("str")], null);
        PyOps.FinalizeOrdinaryClass(cls);
        object? value = cls.Invoke(["not valid"], [], []);
        object? saved = PyObject.GetAttr(value, Name);
        cls.SetAttr(Name, PyNativeFunctions.CreateVariadic(Name, _ => "override"));
        Assert.Equal("override", PyOps.CallMethod(value, Name, [], [], []));
        Assert.Equal(false, PyOps.CallValue(saved, [], [], []));
        Assert.Equal(false, PyOps.CallValue(Root, [value], [], []));
    }

    [Fact]
    public void DescriptorAndArityErrorsPreservePriority()
    {
        Assert.Equal("unbound method str.isidentifier() needs an argument",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [], ["self"], ["a"])).PyMessage);
        Assert.Equal("descriptor 'isidentifier' for 'str' objects doesn't apply to a 'int' object",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [1L], [], [])).PyMessage);
        Assert.Equal("str.isidentifier() takes no arguments (1 given)",
            Assert.Throws<PyTypeError>(() => PyOps.CallMethod("a", Name, [1L], [], [])).PyMessage);
        Assert.Equal("str.isidentifier() takes no keyword arguments",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(PyOps.PrepareMethod("a", Name), [1L], ["x"], [1L])).PyMessage);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(new PyBytes([]), Name));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(new PyByteArray([]), Name));
    }
}

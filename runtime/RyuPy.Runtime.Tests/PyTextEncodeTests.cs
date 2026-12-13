// 绑定、实际字节和错误对象三类证据。直接、PIC、保存与根描述符不能静默丢失 errors。
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyTextEncodeTests
{
    private static byte[] Bytes(object? value) => Assert.IsType<PyBytes>(value).Bytes;
    private static object? Direct(object input, params object?[] args) => PyOps.CallMethod(input, "encode", args, [], []);
    private static object? Root => PyObject.GetAttr(PyType.Get("str"), "encode");

    [Theory]
    [InlineData("ascii", "xmlcharrefreplace", "26233233333B262332383435303B26233132383537383B")]
    [InlineData("latin-1", "xmlcharrefreplace", "E9262332383435303B26233132383537383B")]
    [InlineData("UTF_8", "xmlcharrefreplace", "C3A9E6BCA2F09F9982")]
    [InlineData("US-ASCII", "ignore", "")]
    [InlineData("ISO-8859-1", "replace", "E93F3F")]
    [InlineData("ascii", "replace", "3F3F3F")]
    [InlineData("latin1", "ignore", "E9")]
    public void SharedDispatch(string encoding, string errors, string hex)
    {
        const string s = "é漢🙂";
        byte[] expected = Convert.FromHexString(hex);
        object? saved = PyObject.GetAttr(s, "encode");
        Assert.Same(s, PyObject.GetAttr(saved, "__self__"));
        Assert.Equal(expected, Bytes(Direct(s, encoding, errors)));
        Assert.Equal(expected, Bytes(PyPic.CallMethod2(331, s, "encode", encoding, errors)));
        Assert.Equal(expected, Bytes(PyOps.CallMethod(s, "encode", [], ["errors", "encoding"], [errors, encoding])));
        Assert.Equal(expected, Bytes(PyOps.CallValue(saved, [encoding, errors], [], [])));
        Assert.Equal(expected, Bytes(PyOps.CallValue(saved, [encoding], ["errors"], [errors])));
        Assert.Equal(expected, Bytes(PyOps.CallValue(Root, [s, encoding, errors], [], [])));
        Assert.Equal(expected, Bytes(PyOps.CallValue(Root, [s], ["encoding", "errors"], [encoding, errors])));
    }

    [Fact]
    public void RejectLatinBestFitAndCountCodePointsNotUnits()
    {
        Assert.Equal("a\0é🙂"u8.ToArray(), Bytes(Direct("a\0é🙂")));
        Assert.Equal("???????"u8.ToArray(), Bytes(Direct("ĀĦ—−™€Ａ", "latin1", "replace")));
        Assert.Equal("?"u8.ToArray(), Bytes(Direct("🙂", "ascii", "replace")));
        string split = PyOps.UnicodeFromCodePoints("\0\ud83d\0\ude42");
        foreach (string codec in new[] { "ascii", "latin-1", "utf-8" })
        {
            Assert.Equal("??"u8.ToArray(), Bytes(Direct(split, codec, "replace")));
            Assert.Equal("&#55357;&#56898;"u8.ToArray(), Bytes(Direct(split, codec, "xmlcharrefreplace")));
            Assert.Equal("&#55296;"u8.ToArray(), Bytes(Direct("\ud800", codec, "xmlcharrefreplace")));
            Assert.Empty(Bytes(Direct(split, codec, "ignore")));
        }
        Assert.Equal("🙂"u8.ToArray(), Bytes(Direct("🙂", "utf-8", "xmlcharrefreplace")));
        var failure = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Direct(split));
        Assert.Equal(2L, PyObject.GetAttr(failure, "end"));
        Assert.Same(split, PyObject.GetAttr(failure, "object"));
    }

    [Fact]
    public void ErrorFieldsUseTheOriginalSubclassAndFirstOffendingRun()
    {
        var cls = (PyClass)PyOps.MakeClass("Line", [PyType.Get("str")], null);
        PyOps.FinalizeOrdinaryClass(cls);
        var s = Assert.IsAssignableFrom<PyInstance>(cls.Invoke(["a🙂\ud800z\udfffX"], [], []));
        var saved = PyObject.GetAttr(s, "encode");
        foreach (var error in new[]
        {
            Assert.ThrowsAny<PyUnicodeEncodeError>(() => Direct(s, "ascii")),
            Assert.ThrowsAny<PyUnicodeEncodeError>(() => PyOps.CallValue(saved, [], ["encoding"], ["ascii"])),
            Assert.ThrowsAny<PyUnicodeEncodeError>(() => PyOps.CallValue(Root, [s, "ascii"], [], [])),
        })
        {
            Assert.Same(s, PyObject.GetAttr(error, "object"));
            Assert.Same(s, error.Args[1]);
            Assert.Equal("ascii", PyObject.GetAttr(error, "encoding"));
            Assert.Equal(1L, PyObject.GetAttr(error, "start"));
            Assert.Equal(3L, PyObject.GetAttr(error, "end"));
            Assert.Equal("ordinal not in range(128)", PyObject.GetAttr(error, "reason"));
        }
        var separated = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Direct("a🙂\ud800z\udfff", "u8"));
        Assert.Equal("'utf-8' codec can't encode character '\\ud800' in position 2: surrogates not allowed", separated.PyMessage);
        var grouped = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Direct("é漢🙂X漢", "latin1"));
        Assert.Equal("'latin-1' codec can't encode characters in position 1-2: ordinal not in range(256)", grouped.PyMessage);
        var single = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Direct("🙂", "ascii"));
        Assert.Equal("'ascii' codec can't encode character '\\U0001f642' in position 0: ordinal not in range(128)", single.PyMessage);
    }

    [Fact]
    public void CapturedReceiverSurvivesRebindingAndActualOverridesStillWin()
    {
        var cls = (PyClass)PyOps.MakeClass("Body", [PyType.Get("str")], null);
        PyOps.FinalizeOrdinaryClass(cls);
        var item = Assert.IsAssignableFrom<PyInstance>(cls.Invoke(["字🙂"], [], []));
        var saved = PyOps.CaptureModuleTarget(item, "encode");
        Assert.Same(item, PyObject.GetAttr(saved, "__self__"));
        cls.SetAttr("encode", PyNativeFunctions.CreateVariadic("override", _ => "class"));
        Assert.Equal("class", Direct(item, "ascii", "replace"));
        PyObject.SetAttr(item, "encode", PyNativeFunctions.CreateVariadic("shadow", _ => "instance"));
        Assert.Equal("instance", Direct(item, "ascii", "replace"));
        Assert.Equal("??"u8.ToArray(), Bytes(PyOps.CallCapturedMethod(true, saved, "encode", ["ascii", "replace"], [], [])));
        Assert.Equal("??"u8.ToArray(), Bytes(PyOps.CallValue(Root, [item, "ascii", "replace"], [], [])));
    }

    [Fact]
    public void RejectMergedKeywordDuplicatesBeforeCount()
    {
        var extra = new PyDict();
        extra.Set("errors", "ignore");
        var saved = PyOps.PrepareMethod("é", "encode");
        foreach (var failure in new[]
        {
            Assert.Throws<PyTypeError>(() => PyOps.CallMethod("é", "encode", ["ascii"], ["errors", null], ["strict", extra])),
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(saved, ["ascii"], ["errors", null], ["strict", extra])),
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, ["é", "ascii"], ["errors", null], ["strict", extra])),
        }) Assert.Equal("str.encode() got multiple values for keyword argument 'errors'", failure.PyMessage);
    }

    [Fact]
    public void ValidateOptionsBeforeLookupButResolveHandlersLazily()
    {
        Assert.Equal("abc"u8.ToArray(), Bytes(Direct("abc", "ascii", "bad_handler")));
        Assert.Equal("é"u8.ToArray(), Bytes(Direct("é", "utf-8", "bad_handler")));
        Assert.Equal("unknown error handler name 'bad_handler'",
            Assert.Throws<PyLookupError>(() => Direct("é", "ascii", "bad_handler")).PyMessage);
        Assert.Throws<PyNotImplementedError>(() => Direct("é", "ascii", "backslashreplace"));
        Assert.Throws<PyLookupError>(() => Direct("ok", ""));
        Assert.Throws<PyLookupError>(() => Direct("ok", "a_s_c_i_i"));
        Assert.Throws<PyValueError>(() => Direct("ok", "bogus", "bad\0handler"));
        Assert.ThrowsAny<PyUnicodeEncodeError>(() => Direct("ok", "ascii", "\ud800"));
        Assert.Equal("encode() argument 'errors' must be str, not None",
            Assert.Throws<PyTypeError>(() => Direct("ok", "bogus", PyNone.Instance)).PyMessage);
        Assert.Equal("unbound method str.encode() needs an argument",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [], [], [])).PyMessage);
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, [1L], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallMethod("ok", "encode", ["ascii"], ["encoding"], ["utf-8"]));
        Assert.Throws<PyTypeError>(() => PyOps.CallMethod("ok", "encode", [], ["error"], ["ignore"]));
        var saved = PyOps.PrepareMethod("ok", "encode");
        foreach (var e in new[]
        {
            Assert.Throws<PyTypeError>(() => Direct("ok", "ascii", "ignore", 3L)),
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(saved, ["ascii", "ignore", 3L], [], [])),
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Root, ["ok", "ascii", "ignore", 3L], [], [])),
        }) Assert.Equal("encode() takes at most 2 arguments (3 given)", e.PyMessage);
    }
}

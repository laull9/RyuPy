// 分别验真实默认注册、规范化缓存/原始槽、精确设备类型与增量异常后的恢复。
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyNativeCodecRegistryTests
{
    private static PyCodecInfo Lookup(string label)
    {
        PyNativeModules.Register();
        return Assert.IsType<PyCodecInfo>(PyOps.CallValue(PyModules.ImportAttr("codecs","lookup"), [label], [], []));
    }

    [Fact]
    public void RealRegistryUsesNormalizedOriginalKeyAndSeparateMutableFields()
    {
        var utf = Lookup("UTF-8");
        var alias = Lookup("utf8");
        Assert.Same(utf, Lookup("!!UTF 8!!"));
        Assert.NotSame(utf, alias);
        Assert.True(PyHash.Equal(utf, alias));
        Assert.Equal(PyHash.Of(utf), PyHash.Of(alias));
        Assert.Same(PyModules.ImportAttr("codecs", "CodecInfo"), PyObject.TypeOf(utf));
        var isolated = PyCodecRegistry.Bind(PyCodecs.CreateAttributes(true));
        var info = Assert.IsType<PyCodecInfo>(PyOps.CallValue(isolated["lookup"], ["utf8"], [], []));
        var saved = info.GetItem(0L);
        info.Update("encode", "shadow", false);
        Assert.Equal("shadow", info.Attribute("encode"));
        Assert.Same(saved, info.GetItem(0L));
        Assert.Equal(new byte[] { 65 }, Assert.IsType<PyBytes>(PyOps.CallValue(isolated["encode"], ["A", "utf8"], [], [])).Bytes);
        Assert.True(PyCodecRegistry.HasOriginalLookup(isolated));
        isolated["lookup"] = "lookup";
        Assert.False(PyCodecRegistry.HasOriginalLookup(isolated));
    }

    [Fact]
    public void CodecDevicesUseExactIdentityEvenWhenNamesMatch()
    {
        var utf = Lookup("u8");
        var ascii = Lookup("ascii");
        var latin = Lookup("latin-1");
        object?[] types = [utf.Attribute("incrementaldecoder"), ascii.Attribute("incrementaldecoder"), latin.Attribute("incrementaldecoder")];
        Assert.NotSame(types[0], types[1]);
        Assert.NotSame(types[1], types[2]);
        foreach (var item in types)
        {
            var kind = Assert.IsType<PyNativeType>(item);
            object? device = PyOps.CallValue(kind, [], [], []);
            Assert.Same(kind, PyObject.TypeOf(device));
            Assert.True(kind.Accepts(device));
            foreach (var other in types)
                if (!ReferenceEquals(item, other)) Assert.False(Assert.IsType<PyNativeType>(other).Accepts(device));
        }
    }

    [Fact]
    public void StrictIncrementalFailureDoesNotCommitPrefix()
    {
        var state = new PyCodecDecoderState(PyCodecKind.Utf8);
        Assert.Equal("", state.Decode(new PyBytes([0xe4]), false, "strict"));
        var failure = Assert.Throws<PyCodecDecoder.Failure>(() => state.Decode(new PyBytes([65]), true, "strict"));
        Assert.Equal("invalid continuation byte", failure.Field("reason"));
        Assert.Equal(0L, failure.Field("start"));
        Assert.Equal(1L, failure.Field("end"));
        Assert.Equal(new byte[] { 0xe4 }, state.Save().Bytes);
        Assert.Equal("中", state.Decode(new PyBytes([0xb8, 0xad]), true, "strict"));
        Assert.Empty(state.Save().Bytes);
        Assert.Equal(("���",3), PyCodecDecoder.Decode(PyCodecKind.Utf8, [0xed, 0xa0, 0x80], true, "replace"));
        Assert.Equal(("A��B",4), PyCodecDecoder.Decode(PyCodecKind.Ascii, [65, 128, 255, 66], true, "replace"));
    }

    [Fact]
    public void MemoryCodecLifecycleUsesRealBorrowedStreamAndBinding()
    {
        foreach (string label in new[] { "utf8", "ascii", "latin1" })
        {
            var codec = Lookup(label);
            foreach (string member in new[] { "streamreader", "streamwriter" })
            {
                var backing = new PyIOBinary(new System.IO.MemoryStream());
                var wrapper = Assert.IsType<PyCodecDevice>(PyOps.CallValue(codec.Attribute(member), [backing], [], []));
                var captured = Assert.IsType<PyBuiltinMethod>(wrapper.GetAttr("close"));
                var actual = Assert.IsType<PyBuiltinMethod>(backing.GetAttr("close"));
                Assert.NotSame(captured, actual); Assert.True(captured.SameMethod(actual));
                Assert.Equal(captured.IdentityHash(), actual.IdentityHash());
                Assert.Same(backing, captured.GetMetadata("__self__"));
                Assert.Same(PyType.Get("builtin_function_or_method"), captured.GetMetadata("__class__"));
                Assert.Same(backing, wrapper.GetAttr("stream"));
                Assert.Equal(false, wrapper.GetAttr("closed"));
                Assert.Throws<PyTypeError>(() => captured.Invoke([1L], [], []));
                Assert.False(backing.Closed);
                Assert.Same(wrapper, PyOps.CallValue(wrapper.GetAttr("__enter__"), [], [], []));
                Assert.Same(PyNone.Instance, PyOps.CallValue(wrapper.GetAttr("__exit__"), [PyNone.Instance, PyNone.Instance, PyNone.Instance], [], []));
                Assert.True(backing.Closed); Assert.Equal(true, wrapper.GetAttr("closed"));
                Assert.Same(PyNone.Instance, captured.Invoke([], [], []));
                Assert.Same(wrapper, PyOps.CallValue(wrapper.GetAttr("__enter__"), [], [], []));
            }
        }
    }

    [Fact]
    public void CodecLifecycleDoesNotGiveArbitraryBinaryStreamOrUserObjectAuthority()
    {
        var codec = Lookup("utf8");
        var nonMemory = new PyIOBinary(System.IO.Stream.Null, name: "not-memory");
        var reader = Assert.IsType<PyCodecDevice>(PyOps.CallValue(codec.Attribute("streamreader"), [nonMemory], [], []));
        foreach (var name in new[] { "close", "closed", "__enter__", "__exit__" })
            Assert.Throws<PyNotImplementedError>(() => reader.GetAttr(name));
        Assert.False(nonMemory.Closed);
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(codec.Attribute("streamreader"), [new PyInstance(new PyClass("Pretender"))], [], []));
        Assert.False(nonMemory.Closed);
    }

    [Fact]
    public void UnknownAndKnownUnimplementedAreDifferentAndBOMUnchanged()
    {
        Assert.Throws<PyLookupError>(() => Lookup("nonexistent-ryupy-codec"));
        Assert.Throws<PyNotImplementedError>(() => Lookup("utf-16"));
        Assert.Throws<PyNotImplementedError>(() => Lookup("cp1252"));
        Assert.Throws<PyAttributeError>(() => PyModules.Import("codecs").GetAttr("register"));
        Assert.Equal(new byte[] { 239,187,191 }, Assert.IsType<PyBytes>(PyModules.ImportAttr("codecs","BOM_UTF8")).Bytes);
    }
}

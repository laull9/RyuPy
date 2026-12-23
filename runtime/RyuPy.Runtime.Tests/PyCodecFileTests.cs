// 只测试编译开关、临时文件的相位与安全拒绝。与普通 BOM 工厂和标准流独立。
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyCodecFileTests
{
    [Fact]
    public void RegistrationFollowsRuntimeBuildNotCallerState()
    {
        var module = PyCodecs.CreateAttributes();
#if RYUPY_NATIVE_CODEC_FILE
        Assert.IsType<PyFunction>(module["open"]);
#else
        Assert.False(module.ContainsKey("open"));
#endif
        Assert.False(PyCodecs.CreateAttributes(true).ContainsKey("open"));
        Assert.False(module.ContainsKey("lookup"));
    }

#if RYUPY_NATIVE_CODEC_FILE
    private static object? Call(PyNativeObject file, string name, params object?[] args) =>
        PyOps.CallValue(file.GetAttr(name), args, [], []);

    // 真实 RegisterNative/Import 载体；与 BOM 测试一样用独立注册名，以免污染全局缓存。
    private static PyModule Register()
    {
        string name = "codec_contract_" + Guid.NewGuid().ToString("N");
        var map = PyCodecs.CreateAttributes(BitConverter.IsLittleEndian);
        map["open"] = PyCodecFile.Open(map, name);
        PyModules.RegisterNative(name, map);
        return PyModules.Import(name);
    }

    private static PyNativeObject Open(string path, string mode, string errors = "strict") =>
        Assert.IsType<PyCodecFile>(PyOps.CallValue(Register().GetAttr("open"), [path, mode, "UTF-8", errors], [], []));

    // 独立目录，所有结果只在本用例内比较；不让库误写当前工作目录。
    private static void InDirectory(Action<string> body)
    {
        var directory = Directory.CreateTempSubdirectory("ryupy-codec-");
        try { body(Path.Combine(directory.FullName, "样 本.txt")); }
        finally { directory.Delete(true); }
    }

    [Fact]
    public void OutOfDomainCannotTruncateOrCreate() => InDirectory(path =>
    {
        var module = Register();
        object? saved = module.GetAttr("open");
        byte[] sentinel = [32, 0, 255, 80];
        File.WriteAllBytes(path, sentinel);
        void Deny(params object?[] args)
        {
            Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(saved, args, [], []));
            Assert.Equal(sentinel, File.ReadAllBytes(path));
        }
        foreach (string mode in new[] { "x", "w+", "r+", "rb+", "w+b", "a", "wt", "", "br", "bw" })
            Deny(path, mode, "utf8");
        foreach (object? encoding in new object?[] { "", "ascii", "utf-16", "unknown", "utf-8\0", "utf 8", PyNone.Instance, 7L })
            Deny(path, "w", encoding);
        Deny(path, "w");
        Deny(path, "w", "utf8", "ignore");
        Deny(path, "r", "utf8", "xmlcharrefreplace");
        Deny(path, "w", "utf8", "strict", 0L);
        Deny(new PyPath(path), "w", "utf8");

        var builtins = PyModuleBuiltins.Default;
        object? original = builtins.Get("open");
        try { builtins.Set("open", PyNone.Instance); Deny(path, "w", "utf8"); }
        finally { builtins.Set("open", original); }
        Deny(path + ".absent", "w", "utf-16");
        Assert.False(File.Exists(path + ".absent"));
        File.WriteAllBytes(path + "\ufffd", sentinel);
        Assert.Throws<PyUnicodeEncodeError>(() => Open(path + "\ud800", "w"));
        Assert.Equal(sentinel, File.ReadAllBytes(path + "\ufffd"));
    });

    [Fact]
    public void RejectReboundNativeSlotOrDynamicOverlayBeforeOpening() => InDirectory(path =>
    {
        byte[] sentinel = [255, 1, 0];
        File.WriteAllBytes(path, sentinel);
        foreach (string name in new[] { "builtins", "lookup", "StreamReaderWriter", "open", "__dict__" })
        foreach (bool overlay in new[] { false, true })
        {
            var module = Register();
            object? saved = module.GetAttr("open");
            Assert.Throws<PyAttributeError>(() => module.GetAttr("__dict__"));
            if (overlay) PyModules.SetDynamic(module, name, PyNone.Instance);
            else PyOps.SetAttr(module, name, PyNone.Instance);
            Assert.Same(PyNone.Instance, module.GetAttr(name));
            Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(saved, [path, "w", "utf-8"], [], []));
            Assert.Equal(sentinel, File.ReadAllBytes(path));
        }
    });

    [Fact]
    public void RawCursorDoesNotResetWrapperAndRawCloseIsVisible() => InDirectory(path =>
    {
        File.WriteAllBytes(path, [0xef, 0xbb, 0xbf, 65, 13, 10]);
        var file = Open(path, "r");
        try
        {
            var raw = Assert.IsType<PyIOBinary>(file.GetAttr("stream"));
            Assert.Same(raw, file.GetAttr("stream"));
            Assert.Equal("\ufeffA\r\n", Call(file, "read"));
            Assert.Equal(0L, Call(raw, "seek", 0L));
            Assert.Equal(new byte[] { 0xef, 0xbb, 0xbf }, Assert.IsType<PyBytes>(Call(raw, "read", 3L)).Bytes);
            Assert.Equal("A\r\n", Call(file, "read"));
            Call(raw, "close");
            Assert.True(Assert.IsType<bool>(file.GetAttr("closed")));
            Assert.Same(file, Call(file, "__enter__"));
            Assert.Equal("", Call(file, "read", 0L));
        }
        finally { Call(file, "close"); }
        File.WriteAllText(path, "😀abc");
        file = Open(path, "r");
        try
        {
            Assert.Equal("😀a", Call(file, "read", 2L));
            Assert.Equal(0L, Call(Assert.IsType<PyIOBinary>(file.GetAttr("stream")), "seek", 0L));
            Assert.Equal("b", Call(file, "read", 1L));
            Assert.Equal(0L, Call(file, "tell"));
            Assert.Equal("😀abc", Call(file, "read"));
        }
        finally { Call(file, "close"); }
    });

    [Fact]
    public void CarrySurvivesShortReadFlushErrorAndGrowth() => InDirectory(path =>
    {
        File.WriteAllBytes(path, [65, 0xe2, 0x82]);
        var input = Open(path, "rb");
        try
        {
            Assert.Throws<PyNotImplementedError>(() => Call(input, "read", 1048577L));
            Assert.Equal(0L, Call(input, "tell"));
            Assert.Equal("A", Call(input, "read", 1L));
            Assert.Equal(1L, Call(input, "tell"));
            Assert.Equal("", Call(input, "read", 1L));
            Call(input, "flush");
            using (var stream = File.Open(path, FileMode.Append, FileAccess.Write, FileShare.ReadWrite))
                stream.WriteByte(88);
            var failure = Assert.ThrowsAny<PyUnicodeDecodeError>(() => Call(input, "read"));
            Assert.Equal(new byte[] { 0xe2, 0x82, 88 }, Assert.IsType<PyBytes>(failure.Args[1]).Bytes);
            Assert.Equal(0L, failure.Args[2]);
            Assert.Equal(2L, failure.Args[3]);
            Assert.Equal("'utf-8' codec can't decode bytes in position 0-1: invalid continuation byte", failure.PyMessage);
            using (var stream = File.Open(path, FileMode.Append, FileAccess.Write, FileShare.ReadWrite))
                stream.Write([0xac, 66]);
            Assert.Equal("€B", Call(input, "read"));
        }
        finally { Call(input, "close"); }
        Assert.Equal("", Call(input, "read", 0L));
        Assert.Throws<PyValueError>(() => Call(input, "read"));
        Assert.Throws<PyValueError>(() => Call(input, "flush"));
    });

    [Fact]
    public void RetainPreviousCharactersNotCurrentInvalidChunk() => InDirectory(path =>
    {
        File.WriteAllBytes(path, [0xf0, 0x9f, 0x98, 0x80, 65, 255, 89]);
        var input = Open(path, "r");
        try
        {
            var error = Assert.ThrowsAny<PyUnicodeDecodeError>(() => Call(input, "read", 2L));
            Assert.Equal(new byte[] { 65, 255 }, Assert.IsType<PyBytes>(PyObject.GetAttr(error, "object")).Bytes);
            Assert.Equal(1L, PyObject.GetAttr(error, "start"));
            Assert.Equal(2L, PyObject.GetAttr(error, "end"));
            Assert.Equal(6L, Call(input, "tell"));
            Assert.Equal("😀Y", Call(input, "read", 2L));
        }
        finally { Call(input, "close"); }
    });

    [Fact]
    public void EncodeWholeItemBeforeWriteAndRetainXmlCodePoints() => InDirectory(path =>
    {
        var output = Open(path, "w");
        string split = PyOps.UnicodeFromCodePoints("\0\ud800\0\udc00");
        try
        {
            Assert.IsType<PyNone>(Call(output, "write", "safe\r\n"));
            var error = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Call(output, "write", PyUnicodePoints.Concat("prefix", split)));
            Assert.Equal(6L, PyObject.GetAttr(error, "start"));
            Assert.Equal(8L, PyObject.GetAttr(error, "end"));
            Assert.Throws<PyNotImplementedError>(() => Call(output, "seek", 0L));
            Assert.Equal(6L, Call(output, "tell"));
            Call(output, "flush");
            Assert.Equal("safe\r\n", File.ReadAllText(path));
            Call(output, "write", "ok");
        }
        finally { Call(output, "close"); }
        Assert.Equal("safe\r\nok", File.ReadAllText(path));
        Call(output, "close");
        Assert.Throws<PyValueError>(() => Call(output, "write", "later"));
        output = Open(path, "wb", "xmlcharrefreplace");
        try { Call(output, "write", PyUnicodePoints.Concat("A😀\r", split)); }
        finally { Call(output, "close"); }
        Assert.Equal("A😀\r&#55296;&#56320;", File.ReadAllText(path));
    });
#endif
}

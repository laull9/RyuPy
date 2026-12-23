// 编译期专用实验：原生 UTF-8 编码读写包装，仅管理自己打开的二进制文件。
#if RYUPY_NATIVE_CODEC_FILE
using System;
using System.Buffers;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace RyuPy.Runtime;

internal sealed class PyCodecFile(PyIOBinary binary, string encoding, string errors) : PyNativeObject
{
    private byte[] _tail = [];
    private string _text = "";
    public override string TypeName => "StreamReaderWriter";

    // 由原生工厂签发；模块名是注册端常量，不能由 Python 调用者选择。
    internal static PyFunction Open(Dictionary<string, object?> module, string owner = "codecs")
    {
        PyFunction? entry = null;
        entry = PyNativeFunctions.Create("open", ["filename", "mode", "encoding", "errors", "buffering"],
            [null, "r", PyNone.Instance, "strict", -1L], 1, a => PyIO.Guard(() => Bind(module, owner, entry!, a)));
        return entry;
    }

    private static object Bind(Dictionary<string, object?> module, string owner, PyFunction entry, object?[] a)
    {
        // 实验契约有意先于底层 open 拒绝超域请求；未知 codec 也不截断原文件。
        if (a[0] is not string path || a[1] is not string mode || mode is not ("r" or "rb" or "w" or "wb")
            || a[2] is not string name || !Supported(name)
            || a[3] is not string errors || errors is not ("strict" or "xmlcharrefreplace")
            || (errors != "strict" && mode[0] != 'w') || a[4] is not -1L)
            throw new PyNotImplementedError("codecs.open: requires a text path, r/rb/w/wb, UTF-8, strict or write xmlcharrefreplace and default buffering");
        // RegisterNative 捕获同一字典；另查优先于它的 legacy 动态槽与已导入模块，不能只守字典。
        if (PyProvider.Current is not null || !PyModules.TryCached(owner, out var live)
            || !live.IsNativeRegistration || live.ForeignObject is not null || live.Name != owner
            || live.DynamicAttributes.Count != 0 || !module.TryGetValue("open", out var exported)
            || !ReferenceEquals(entry, exported) || !ReferenceEquals(entry, live.GetAttr("open"))
            || (module.ContainsKey("lookup") && !PyCodecRegistry.HasOriginalLookup(module)) || module.ContainsKey("StreamReaderWriter")
            || module.ContainsKey("builtins") || module.ContainsKey("__dict__")
            || (PyModules.TryCached("builtins", out var builtins) && (!builtins.IsNativeRegistration
                || builtins.ForeignObject is not null || builtins.Name != "builtins"
                || builtins.DynamicAttributes.ContainsKey("open") || builtins.DynamicAttributes.ContainsKey("__dict__")))
            || !PyModuleBuiltins.Default.TryGet("open", out object? actual)
            || !ReferenceEquals(actual, PyOps.BuiltinFunction("open")))
            throw new PyNotImplementedError("codecs.open: requires native standard bindings");
        // CLR 文件系统 API 可能替换非法代理项；不能误写同名 U+FFFD 路径。
        PyUnicodePoints.ValidateUtf8(path);
        var file = (PyIOBinary)PyIO.Open([path, mode[0] == 'r' ? "rb" : "wb", -1L], [], [])!;
        try { return new PyCodecFile(file, name, errors); }
        catch { file.Close(); throw; }
    }

    private static bool Supported(string name) => name.Length is 2 or 4 or 5
        && name.ToLowerInvariant() is "utf-8" or "utf8" or "utf_8" or "u8";

    public override object? GetAttr(string name) => name switch
    {
        "stream" => binary, "encoding" => encoding, "errors" => errors,
        "close" or "closed" or "flush" or "name" or "mode" or "tell" or "readable" or "writable" => binary.GetAttr(name),
        "__enter__" => PyNativeFunctions.Create(name, [], [], 0, _ => this),
        "__exit__" => PyNativeFunctions.Create(name, ["type", "value", "tb"], [null, null, null], 3,
            _ => { binary.Close(); return null; }),
        "read" => PyNativeFunctions.Create(name, ["size"], [-1L], 0, a => Read(a[0])),
        "write" => PyNativeFunctions.Create(name, ["data"], [null], 1, a => Write(a[0])),
        "seek" or "reset" or "readlines" or "readline" or "writelines" or "reader" or "writer" =>
            throw new PyNotImplementedError("codecs.open: unsupported stream operation " + name),
        _ => throw Missing(name),
    };

    private string Read(object? size)
    {
        if (!PyInt.IsInt(size)) throw new PyTypeError("codecs.open read size must be an integer");
        long n;
        try { n = PyIO.Index(size); }
        catch (PyOverflowError) { throw new PyOverflowError("cannot fit 'int' into an index-sized integer"); }
        if (n == 0) return "";
        if (n > (1 << 20)) throw new PyNotImplementedError("codecs.open: explicit size exceeds the 1 MiB experiment limit");
        // 每个底层步骤至多请求 n 字节而非剩余字符数；子流出错时保留之前提交的字符及断尾。
        object? read = binary.GetAttr("read");
        while (n < 0 || PyText.Length(_text) < n)
        {
            if (binary.Closed) throw new PyValueError("read of closed file");
            var bytes = (PyBytes)PyOps.CallValue(read, [n < 0 ? -1L : n], [], [])!;
            if (bytes.Count == 0) break;
            PyBytes raw = _tail.Length == 0 ? bytes : new PyBytes([.. _tail, .. bytes.Bytes]);
            int count = Prefix(raw);
            string decoded = PyEncoding.Decode(raw.Span[..count], "utf-8");
            _tail = raw.Span[count..].ToArray();
            _text += decoded;
        }
        int end = n < 0 ? -1 : PyText.OffsetOf(_text, n);
        string result = end < 0 ? _text : _text[..end];
        _text = end < 0 ? "" : _text[end..];
        return result;
    }

    private static int Prefix(PyBytes raw)
    {
        int at = 0;
        while (at < raw.Count)
        {
            var tail = raw.Span[at..];
            var state = Rune.DecodeFromUtf8(tail, out _, out int width);
            if (state == OperationStatus.Done) { at += width; continue; }
            // CP 仅见 ED A0..BF 时等待后续第三字节；CLR 可在第二字节即报错。
            if (state == OperationStatus.NeedMoreData || tail.Length == 2 && tail[0] == 0xed && tail[1] is >= 0xa0 and <= 0xbf) break;
            string reason = tail[0] is >= 0xc2 and <= 0xf4 ? "invalid continuation byte" : "invalid start byte";
            throw (PyBaseException)PyErrors.PrepareRaise(new BadInput(raw, at, at + width, reason));
        }
        return at;
    }

    internal sealed class BadInput : PyUnicodeDecodeError
    {
        internal BadInput(PyBytes raw, int start, int end, string reason)
            : base("UnicodeDecodeError", "", ["utf-8", raw, (long)start, (long)end, reason])
        {
            PyMessage = end == start + 1
                ? FormattableString.Invariant($"'utf-8' codec can't decode byte 0x{raw.Bytes[start]:x2} in position {start}: {reason}")
                : FormattableString.Invariant($"'utf-8' codec can't decode bytes in position {start}-{end - 1}: {reason}");
        }
        // ValueError 的位置参数默认格式化整组 args；不能将输入数据嵌入用户错误消息。
        public override string PyMessage { get; }
    }

    internal sealed class BadOutput(string description, object?[] args)
        : PyUnicodeEncodeError("UnicodeEncodeError", "", args)
    {
        public override string PyMessage => description;
    }

    internal static object? Field(PyBaseException error, string name) => name switch
    {
        "encoding" => error.Args[0], "object" => error.Args[1], "start" => error.Args[2],
        "end" => error.Args[3], "reason" => error.Args[4],
        _ => throw new PyAttributeError($"'{error.PyTypeName}' object has no attribute '{name}'"),
    };

    private object? Write(object? value)
    {
        string text = PyStringLayout.RequireRaw(value);
        if (errors == "strict")
        {
            try { _ = PyTextFileWriter.StrictLength(value!, text); }
            catch (PyUnicodeEncodeError e) { throw (PyBaseException)PyErrors.PrepareRaise(new BadOutput(e.PyMessage, e.Args)); }
        }
        else text = EscapeInvalid(text);
        var bytes = new PyBytes(PyEncoding.Encode(text, "utf-8"));
        PyOps.CallValue(binary.GetAttr("write"), [bytes], [], []);
        return null;
    }

    // 不将两个独立代理项错误拼成补充平面字符；不翻译 CR/LF、也不对普通字符做 XML 转义。
    private static string EscapeInvalid(string text)
    {
        StringBuilder? output = null; int start = 0;
        for (int index = 0; index < text.Length;)
        {
            int width = PyText.CodePointWidth(text, index);
            if (width == 1 && char.IsSurrogate(text[index]))
            {
                output ??= new StringBuilder();
                output.Append(text, start, index - start).Append("&#")
                    .Append(((int)text[index]).ToString(CultureInfo.InvariantCulture)).Append(';');
                start = index + 1;
            }
            index += width;
        }
        return output is null ? text : output.Append(text, start, text.Length - start).ToString();
    }
}
#endif

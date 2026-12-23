// 显式实验：仅从真实纯托管 BytesIO 创建 UTF-8 文本视图，保留缓冲别名与连接状态。
// 不把任意原生类型放进用户类基类校验器；默认构建与外部 ABI 不涉及本类型。
#if NATIVE_UTF8_BUFFER
using System;
using System.IO;
using System.Text;
namespace RyuPy.Runtime;

internal sealed partial class PyUtf8Buffer : PyNativeObject
{
#if NATIVE_UTF8_BUFFER_INIT
    private string? encoding;
    private string? newline;
    private bool lineBuffering, through, initialized;
#else
    private readonly string encoding;
    private readonly string? newline;
    private readonly bool lineBuffering, through;
#endif
    private static readonly UTF8Encoding Strict = new(false, true);
    private const int Chunk = 8192;
    private PyIOBinary? owner;
    private MemoryStream? raw;
    private readonly MemoryStream writes = new();
    private readonly PyUtf8BufferReader reader = new();

#if NATIVE_UTF8_BUFFER_INIT
    private PyUtf8Buffer() { }
    internal static object? Create(object?[] args, string[] names, object?[] values)
    {
        var result = new PyUtf8Buffer();
        result.Initialize(args, names, values);
        return result;
    }
#else
    private PyUtf8Buffer(PyIOBinary owner, MemoryStream raw, string encoding, string? newline, bool lines, bool through)
    { this.owner = owner; this.raw = raw; this.encoding = encoding; this.newline = newline; lineBuffering = lines; this.through = through; }

    private static readonly PyFunction Constructor = PyNativeFunctions.Create("TextIOWrapper",
        ["buffer", "encoding", "errors", "newline", "line_buffering", "write_through"],
        [null, null, null, null, false, false], 1, a =>
        {
            // 两个开关不调用用户 bool/index；其它参数和任意文件、流适配器明确不在本合同。
            if (a[4] is not bool lines || a[5] is not bool through)
                throw OutOfScope("non-bool buffering flag");
            if (a[1] is not string encoding || !(encoding.Equals("utf-8", StringComparison.OrdinalIgnoreCase)
                || encoding.Equals("utf8", StringComparison.OrdinalIgnoreCase)))
                throw OutOfScope("encoding other than explicit utf-8");
            if (!PyIO.IsNone(a[2]) && a[2] is not "strict") throw OutOfScope("non-strict codec policy");
            string? newline = PyIO.Newline(a[3]);
            if (a[0] is not PyIOBinary binary || binary.BorrowBytes() is not { } stream)
                throw OutOfScope("buffer without exact native BytesIO storage");
            if (binary.Closed) throw Closed();
            return new PyUtf8Buffer(binary, stream, encoding, newline, lines, through);
        });
    internal static object? Create(object?[] args, string[] names, object?[] values) =>
        PyIO.Guard(() => Constructor.Invoke(args, names, values));
#endif

    private static PyNotImplementedError OutOfScope(string why) => new("native UTF-8 buffer: " + why);
    private static PyValueError Closed() => new("I/O operation on closed file.");
    private PyIOBinary Attached()
    {
#if NATIVE_UTF8_BUFFER_INIT
        CheckInitialized();
#endif
        return owner ?? throw new PyValueError("underlying buffer has been detached");
    }
    private MemoryStream Open() => !Attached().Closed ? raw! : throw Closed();
    private void Flush(MemoryStream stream)
    {
        if (writes.Length == 0) return;
        // 一次写入，之后仍由同一个原始 BytesIO 对象观察游标与字节。
        stream.Write(writes.GetBuffer(), 0, checked((int)writes.Length)); writes.SetLength(0);
    }
    private object? Finish(bool detach)
    {
        var buffer = Attached();
        if (!detach && buffer.Closed) return PyNone.Instance;
        Flush(Open());
        if (detach) { owner = null; raw = null; reader.Reset(); return buffer; }
        buffer.Close(); return PyNone.Instance;
    }
    private long Write(object? item)
    {
        if (!PyStringLayout.TryGet(item, out string text))
            throw new PyTypeError($"write() argument must be str, not {(PyIO.IsNone(item) ? "None" : PyRepr.TypeName(item))}");
        var stream = Open();
        byte[] encoded = PyTextFileWriter.Encode(text, newline, Strict, out long count);
        // 大写入直接送到底层，不在视图内再保留与单次输入等长的暂存数组。
        if (through || writes.Length + encoded.Length >= Chunk || (lineBuffering && (text.Contains('\r') || text.Contains('\n'))))
        { Flush(stream); stream.Write(encoded); }
        else writes.Write(encoded);
        reader.Reset(); return count;
    }
    private object Read(object? size)
    {
        long count = PyIO.IsNone(size) ? -1 : PyIO.Index(size);
        var stream = Open(); Flush(stream);
        return reader.Read(stream, count, newline);
    }
    private long Tell()
    {
        var stream = Open(); Flush(stream);
        if (reader.HasBuffered) throw OutOfScope("opaque tell cookie with decoded read-ahead");
        return stream.Position;
    }
    private long Seek(object? cookie, object? origin)
    {
        long whence = PyIO.Index(origin);
        var stream = Open();
        long offset = PyIO.Index(cookie);
        if (whence is < 0 or > 2) throw new PyValueError("invalid whence (" + whence + ", should be 0, 1 or 2)");
        if (whence != 0 && offset != 0) throw new PyUnsupportedOperation(whence == 1
            ? "can't do nonzero cur-relative seeks" : "can't do nonzero end-relative seeks");
        if (offset < 0) throw new PyValueError("negative seek position " + offset);
        if (whence == 1) offset = Tell();
        Flush(stream); reader.Reset();
        stream.Position = whence == 2 ? stream.Length : offset;
        return stream.Position;
    }

#if NATIVE_UTF8_BUFFER_SUBCLASS
    public override string TypeName => Subtype?.Name ?? "TextIOWrapper";
    public override object? GetAttr(string name)
    {
        if (Subtype is not null && TrySubtypeAttr(name, out var result)) return result;
        return RootAttr(name);
    }
    private object? RootAttr(string name) => name switch
#else
    public override string TypeName => "TextIOWrapper";
    public override object? GetAttr(string name) => name switch
#endif
    {
        "__class__" => PyTextStreamIdentity.Type,
#if NATIVE_UTF8_BUFFER_INIT
        "__init__" => new TextInitializer(this), "__new__" => PyBaseObjectMethods.Unbound("__new__"),
        "encoding" => (object?)encoding ?? PyNone.Instance, "errors" => CheckInitialized(),
#else
        "encoding" => encoding, "errors" => "strict",
#endif
        "buffer" => (object?)owner ?? PyNone.Instance, "closed" => Attached().Closed,
        "newlines" => Newlines(),
        "line_buffering" => lineBuffering, "write_through" => through,
        "read" or "write" or "flush" or "close" or "detach" or "seek" or "tell" or "seekable"
            or "readable" or "writable" or "isatty" or "__enter__" or "__exit__" => new PyBuiltinMethod(this, name,
                static (self, method, args, names, _) => PyIO.Guard(() => ((PyUtf8Buffer)self).Call(method, args, names))),
        "reconfigure" or "truncate" or "readline" or "readlines" or "writelines" or "__iter__" or "__next__"
            => new PyBuiltinMethod(this, name, static (_, method, _, _, _) => throw OutOfScope(method)),
        _ => throw Missing(name),
    };

    private object Newlines() { _ = Attached(); return reader.Newlines; }

    private object? Call(string name, object?[] args, string[] names)
    {
        if (names.Length != 0) throw new PyTypeError($"TextIOWrapper.{name}() takes no keyword arguments");
        int n = args.Length;
        if (name == "read" && n > 1) throw new PyTypeError($"read expected at most 1 argument, got {n}");
        if (name == "seek" && n is not (1 or 2)) throw new PyTypeError($"seek expected {(n == 0 ? "at least 1 argument" : "at most 2 arguments")}, got {n}");
        if (name == "write" && n != 1) throw new PyTypeError($"TextIOWrapper.write() takes exactly one argument ({n} given)");
        if (name == "__exit__" && n != 3) throw new PyTypeError("expected three context manager arguments");
        if (name is not ("read" or "write" or "seek" or "__exit__") && n != 0)
            throw new PyTypeError($"TextIOWrapper.{name}() takes no arguments ({n} given)");
        switch (name)
        {
            case "write": return Write(args[0]);
            case "read": return Read(n == 0 ? null : args[0]);
            case "flush": Flush(Open()); return PyNone.Instance;
            case "close": case "__exit__": return Finish(false);
            case "detach": return Finish(true);
            case "tell": return Tell();
            case "seek": return Seek(args[0], n == 2 ? args[1] : 0L);
            case "__enter__": _ = Open(); return this;
            default: _ = Open(); return name != "isatty";
        }
    }
}
#endif

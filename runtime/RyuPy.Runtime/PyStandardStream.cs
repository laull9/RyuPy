using System;
using System.IO;

namespace RyuPy.Runtime;

/// <summary>标准文本流的原生包装；只包装进程已拥有的流，不额外打开用户路径。</summary>
public sealed class PyStandardStream : PyNativeObject, IPyIterator
{
    private readonly TextReader? _reader;
    private readonly TextWriter? _writer;
    private readonly string _name;
    private bool _closed;
    private bool _skipLineFeed;
    private object? _current;

    /// <summary>创建输入或输出包装。</summary>
    public PyStandardStream(string name, TextReader? reader, TextWriter? writer)
    { _name = name; _reader = reader; _writer = writer; }

    /// <inheritdoc />
    public override string TypeName => "TextIOWrapper";

    /// <summary>静态print共用此入口，避免为每个值重新创建绑定函数。</summary>
    public void Write(string text)
    {
        CheckOpen();
        if (_writer is null) throw new PyUnsupportedOperation("not writable");
        PyIO.Guard(() => { _writer.Write(TranslateOutput(text, OperatingSystem.IsWindows())); return PyNone.Instance; });
    }

    /// <summary>标准输出 newline=None 的宿主策略；纯函数参数允许在 Unix 验证 Windows 分支。</summary>
    /// <remarks>每个 LF 都翻译，包括已有 CRLF；不读取 TextWriter.NewLine，也不改用户替换的输出对象。</remarks>
    public static string TranslateOutput(string text, bool windows)
    {
        // Unix 常见路径与 Windows 无 LF 路径原样返回，不分配新文本。
        if (!windows || text.IndexOf('\n') < 0) return text;
        return text.Replace("\n", "\r\n", StringComparison.Ordinal);
    }

    /// <summary>显式刷新输出。</summary>
    public void Flush() { CheckOpen(); PyIO.Guard(() => { _writer?.Flush(); return PyNone.Instance; }); }

    private void CheckOpen() { if (_closed) throw new PyValueError("I/O operation on closed file."); }

    // TextIOWrapper 先取真实字符串载荷，再检查流。不能调用子类的 __str__ 或 encode。
    private long WriteItem(object? item)
    {
        if (!PyStringLayout.TryGet(item, out string text))
        {
            // 保留外部字符串原有的标量读取及错误传播；不做隐式转换。
            if (item is IPyForeignObject or PyInstance { ForeignInstance: not null })
                text = PyCast.ToStr(item);
            else
                throw new PyTypeError($"write() argument must be str, not {(PyIO.IsNone(item) ? "None" : PyRepr.TypeName(item))}");
        }
        CheckOpen();
        if (_writer is null) throw new PyUnsupportedOperation("not writable");
        long count = StrictLength(item!, text);
        Write(text);
        return count;
    }

    // 在换行转换或交给宿主之前检查整个写入项，避免替换、半写和相邻独立代理项合并。
    private static long StrictLength(object item, string text)
    {
        int offset = text.AsSpan().IndexOfAnyInRange((char)0xd800, (char)0xdfff);
        if (offset < 0) return text.Length;
        int count = offset;
        for (; offset < text.Length; count++)
        {
            int width = PyText.CodePointWidth(text, offset);
            if (width == 1 && char.IsSurrogate(text[offset]))
            {
                int end = offset + 1;
                while (end < text.Length && char.IsSurrogate(text[end]) && PyText.CodePointWidth(text, end) == 1)
                    end++;
                throw new InvalidText(item, count, count + (end - offset), text[offset]);
            }
            offset += width;
        }
        return count;
    }

    private sealed class InvalidText(object item, int start, int end, char invalid)
        : PyUnicodeEncodeError("UnicodeEncodeError", "",
            ["utf-8", item, (long)start, (long)end, "surrogates not allowed"])
    {
        public override string PyMessage => end == start + 1
            ? FormattableString.Invariant($"'utf-8' codec can't encode character '\\u{(int)invalid:x4}' in position {start}: surrogates not allowed")
            : FormattableString.Invariant($"'utf-8' codec can't encode characters in position {start}-{end - 1}: surrogates not allowed");
    }

    private PyFunction BindWriter(string name)
    {
        bool one = name == "write";
        var signature = PySignature.Create(name, [one ? "text" : "lines"], ["posonly"], ["0"]);
        return new PyFunction(name, signature, (_, args, names, _) =>
        {
            if (names.Length != 0)
                throw new PyTypeError(one ? "TextIOWrapper.write() takes no keyword arguments"
                    : "_IOBase.writelines() takes no keyword arguments");
            if (args.Length != 1)
                throw new PyTypeError($"TextIOWrapper.{name}() takes exactly one argument ({args.Length} given)");
            if (one) return WriteItem(args[0]);
            // 先检查关闭，是否可写则逐项检查。空序列不会触发只读流的写入。
            CheckOpen();
            var iterator = PyIter.Create(args[0]!);
            while (iterator.MoveNext()) WriteItem(iterator.Current());
            return PyNone.Instance;
        }, [null], false);
    }

    private string Read(long size, bool line)
    {
        CheckOpen();
        if (_reader is null) throw new PyUnsupportedOperation("not readable");
        if (size < -1) size = -1;
        var output = new System.Text.StringBuilder();
        while (size != 0)
        {
            int next = _reader.Read();
            // CR 已足以结束当前行；仅下次确需读取时吞一个可选 LF，避免 Peek 等待下一行。
            // Read 抛错时保留未决状态；非 LF 后继仍在本轮处理，不能误吞。
            if (_skipLineFeed)
            {
                _skipLineFeed = false;
                if (next == '\n') continue;
            }
            if (next < 0) break;
            // 标准输入按通用换行和Unicode码点计数，不暴露UTF-16半个代理项。
            if (next == '\r') { _skipLineFeed = true; next = '\n'; }
            output.Append((char)next);
            if (char.IsHighSurrogate((char)next) && _reader.Peek() >= 0 && char.IsLowSurrogate((char)_reader.Peek()))
                output.Append((char)_reader.Read());
            if (size > 0) size--;
            if (line && next == '\n') break;
        }
        return output.ToString();
    }

    /// <inheritdoc />
    public override object? GetAttr(string name) => name switch
    {
        "__class__" => PyTextStreamIdentity.Type,
        "name" => _name, "mode" => _reader is null ? "w" : "r", "encoding" => "utf-8",
        "errors" => "strict", "closed" => _closed,
        "write" or "writelines" => BindWriter(name),
        "read" or "readline" => PyNativeFunctions.Create(name, ["size"], [-1L], 0,
            args => PyIO.Guard(() => Read(PyCast.ToInt64(args[0]), name == "readline"))),
        "flush" => PyNativeFunctions.Create(name, [], [], 0, _ => { Flush(); return PyNone.Instance; }),
        "close" => PyNativeFunctions.Create(name, [], [], 0, _ =>
        { if (!_closed) _writer?.Flush(); _closed = true; return PyNone.Instance; }),
        "readable" => PyNativeFunctions.Create(name, [], [], 0, _ => { CheckOpen(); return _reader is not null; }),
        "writable" => PyNativeFunctions.Create(name, [], [], 0, _ => { CheckOpen(); return _writer is not null; }),
        "seekable" => PyNativeFunctions.Create(name, [], [], 0, _ => { CheckOpen(); return false; }),
        "isatty" => PyNativeFunctions.Create(name, [], [], 0, _ =>
        { CheckOpen(); return _reader is not null ? !Console.IsInputRedirected : _name == "<stderr>" ? !Console.IsErrorRedirected : !Console.IsOutputRedirected; }),
        "__enter__" => PyNativeFunctions.Create(name, [], [], 0, _ => { CheckOpen(); return this; }),
        "__exit__" => PyNativeFunctions.Create(name, ["type", "value", "traceback"], [null, null, null], 3,
            _ => { if (!_closed) _writer?.Flush(); _closed = true; return false; }),
        "__iter__" => PyNativeFunctions.Create(name, [], [], 0, _ => { CheckOpen(); return this; }),
        "__next__" => PyNativeFunctions.Create(name, [], [], 0, _ => MoveNext() ? Current() : throw new PyStopIteration()),
        _ => throw Missing(name),
    };

    /// <inheritdoc />
    public bool MoveNext() { string line = Read(-1, true); _current = line; return line.Length > 0; }
    /// <inheritdoc />
    public object? Current() => _current;
}

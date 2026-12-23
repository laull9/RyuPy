// str.encode：所有入口在真实属性选择、实参求值与星号展开之后共用绑定器。
// 不接管 bytes、文件、stdout 或外部 codec 注册，不把 CLR 的替代回退当作 Python 编码策略。
using System;
using System.Globalization;
using System.Text;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    internal static PyBytes EncodeText(object receiver, object?[] args, string[] names, object?[] values)
    {
        string text = PyStringLayout.RequireRaw(receiver);
        // 最常用的无参调用不创建绑定对象、配置、参数数组或规范化字符串。
        if (args.Length == 0 && names.Length == 0)
            return PyTextEncoder.Encode(receiver, text, "utf-8", "strict");
        // 普通双星号字典由 FlattenArgs 按序展开而不去重；重复关键字先于绑定器的参数个数错误。
        if (names.Length > 1)
        {
            if (names.Length == 2)
            {
                if (names[0] == names[1]) throw Duplicate(names[0]);
            }
            else
            {
                var seen = new System.Collections.Generic.HashSet<string>(StringComparer.Ordinal);
                foreach (string name in names) if (!seen.Add(name)) throw Duplicate(name);
            }
        }
        int total = args.Length + names.Length;
        if (total > 2)
            throw BindError($"encode() takes at most 2 {(args.Length == 0 ? "keyword arguments" : "arguments")} ({total} given)");
        object? encoding = args.Length > 0 ? args[0] : "utf-8";
        object? errors = args.Length > 1 ? args[1] : "strict";
        for (int i = 0; i < names.Length; i++)
        {
            switch (names[i])
            {
                case "encoding":
                    if (args.Length > 0) throw BindError("argument for encode() given by name ('encoding') and position (1)");
                    encoding = values[i];
                    break;
                case "errors":
                    errors = values[i];
                    break;
                default: throw BindError($"'{names[i]}' is an invalid keyword argument for encode()");
            }
        }
        // 先冻结所有参数引用，再读取标量；不能让外部读取回调重入并改写 PIC 临时实参数组。
        return PyTextEncoder.Encode(receiver, text, Option(encoding, "encoding"), Option(errors, "errors"));

        static PyBaseException Duplicate(string name) => BindError($"str.encode() got multiple values for keyword argument '{name}'");
        static PyBaseException BindError(string message) => (PyBaseException)PyErrors.PrepareRaise(new PyTypeError(message));

        static string Option(object? value, string key)
        {
            if (!TryAsText(value, out string raw))
                throw BindError($"encode() argument '{key}' must be str, not {(value is null or PyNone ? "None" : PyRepr.TypeName(value))}");
            if (raw is "utf-8" or "utf8" or "ascii" or "latin-1" or "latin1"
                or "strict" or "replace" or "ignore" or "xmlcharrefreplace") return raw;
            // 参数名本身必须是可作 UTF-8 C 字符串的文本；这早于编码表及错误处理器查询。
            if (raw.AsSpan().IndexOfAnyInRange((char)0xd800, (char)0xdfff) >= 0)
                PyTextEncoder.ValidateName(value!, raw);
            if (raw.Contains('\0')) throw (PyBaseException)PyErrors.PrepareRaise(new PyValueError("embedded null character"));
            return raw;
        }
    }
}

internal static class PyTextEncoder
{
    // 只读严格编码器：Latin1 缺省 best-fit 甚至会把 U+0100 变成 A。
    private static readonly Encoding Utf8 = new UTF8Encoding(false, true);
    private static readonly Encoding Ascii = Encoding.GetEncoding(20127, EncoderFallback.ExceptionFallback, DecoderFallback.ExceptionFallback);
    private static readonly Encoding Latin1 = Encoding.GetEncoding(28591, EncoderFallback.ExceptionFallback, DecoderFallback.ExceptionFallback);

    internal static PyBytes Encode(object source, string text, string name, string errors)
    {
        Encoding codec = Resolve(name);
        // CLR 的严格 UTF-8 能识别孤立代理项，不能区分显式相邻的两个独立代理码点。
        if (!PyUnicodePoints.Has(text))
        {
            try { return new PyBytes(codec.GetBytes(text)); }
            catch (EncoderFallbackException) { /* 仅失败时按 Python 码点重算坐标。 */ }
        }
        return Rewrite(source, text, codec, errors);
    }

    private static Encoding Resolve(string name)
    {
        if (name is "utf-8" or "utf8" or "utf_8" or "u8") return Utf8;
        if (name == "ascii") return Ascii;
        if (name is "latin-1" or "latin1") return Latin1;
        // 显式列出基本别名；不能删除任意 '-' 和 '_'，也不能把空串当作缺省。
        return name.ToLowerInvariant() switch
        {
            "utf-8" or "utf8" or "utf_8" or "utf 8" or "u8" or "utf" => Utf8,
            "ascii" or "us-ascii" or "us_ascii" or "ansi_x3.4-1968" => Ascii,
            "latin-1" or "latin1" or "latin_1" or "latin 1" or "latin" or "l1"
                or "iso8859-1" or "iso-8859-1" or "iso_8859_1" or "iso8859_1" or "cp819" => Latin1,
            _ => throw Own(new PyLookupError($"unknown encoding: {name}")),
        };
    }

    internal static void ValidateName(object source, string name)
    {
        try { _ = PyTextFileWriter.StrictLength(source, name); }
        catch (PyUnicodeEncodeError error) { throw Own(new Failure(error.PyMessage, error.Args)); }
    }

    private static PyBaseException Own(PyBaseException error) => (PyBaseException)PyErrors.PrepareRaise(error);

    private static PyBytes Rewrite(object source, string text, Encoding codec, string errors)
    {
        int limit = ReferenceEquals(codec, Ascii) ? 128 : ReferenceEquals(codec, Latin1) ? 256 : 0;
        bool Invalid(int point) => limit == 0 ? point is >= 0xd800 and <= 0xdfff : point >= limit;
        // 进入此处必有错误，正常模式下到此才解析策略；未实现的已知处理器不冒充未知名字。
        if (errors is not ("strict" or "ignore" or "replace" or "xmlcharrefreplace"))
        {
            if (errors is "backslashreplace" or "namereplace" or "surrogatepass" or "surrogateescape")
                throw Own(new PyNotImplementedError($"str.encode: unsupported error handler '{errors}'"));
            throw Own(new PyLookupError($"unknown error handler name '{errors}'"));
        }
        StringBuilder? result = null;
        int copied = 0, position = 0;
        for (int i = 0; i < text.Length; position++)
        {
            int point = Next(text, i, out int width);
            if (!Invalid(point)) { i += width; continue; }
            if (errors == "strict")
            {
                int end = position + 1;
                for (int j = i + width; j < text.Length;)
                {
                    if (!Invalid(Next(text, j, out int advance))) break;
                    j += advance;
                    end++;
                }
                throw FailureAt(source, limit, point, position, end);
            }
            result ??= new StringBuilder();
            result.Append(text, copied, i - copied);
            if (errors == "replace") result.Append('?');
            else if (errors == "xmlcharrefreplace")
                result.Append("&#").Append(point.ToString(CultureInfo.InvariantCulture)).Append(';');
            i += width;
            copied = i;
        }
        if (result is null) throw Own(new PyRuntimeError("encoder rejected representable text"));
        return new PyBytes(codec.GetBytes(result.Append(text, copied, text.Length - copied).ToString()));
    }

    private static int Next(string text, int index, out int width)
    {
        width = PyText.CodePointWidth(text, index);
        return width == 1 ? text[index] : char.ConvertToUtf32(text, index);
    }

    private static PyBaseException FailureAt(object source, int limit, int point, int start, int end)
    {
        string codec = limit switch { 128 => "ascii", 256 => "latin-1", _ => "utf-8" };
        string reason = limit == 0 ? "surrogates not allowed" : FormattableString.Invariant($"ordinal not in range({limit})");
        string escaped = point < 256 ? $"\\x{point:x2}" : point < 65536 ? $"\\u{point:x4}" : $"\\U{point:x8}";
        string message = end == start + 1
            ? FormattableString.Invariant($"'{codec}' codec can't encode character '{escaped}' in position {start}: {reason}")
            : FormattableString.Invariant($"'{codec}' codec can't encode characters in position {start}-{end - 1}: {reason}");
        return Own(new Failure(message, [codec, source, (long)start, (long)end, reason]));
    }

    internal sealed class Failure(string message, object?[] args)
        : PyUnicodeEncodeError("UnicodeEncodeError", "", args)
    {
        public override string PyMessage => message;
        internal object? Field(string name) => name switch
        {
            "encoding" => Args[0], "object" => Args[1], "start" => Args[2], "end" => Args[3], "reason" => Args[4],
            _ => throw new PyAttributeError($"'{PyTypeName}' object has no attribute '{name}'"),
        };
    }
}

// GNU .mo v0/v1 严格解码和单目录查找。以 CPython 3.12.13 Lib/gettext.py 为对照，
// 许可见 third_party/python。仅用于私有内核，不注册 struct、codecs 或 gettext。
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Numerics;
using System.Text;

namespace RyuPy.Runtime;

internal sealed class PyMoCatalog
{
    private readonly Dictionary<string, string> messages = new(StringComparer.Ordinal);
    private readonly Dictionary<(string, int), string> plurals = new();
    private PyPluralRule? rule;
    private static readonly Encoding Utf8 = new UTF8Encoding(false, true);
    private static readonly Encoding Ascii = Encoding.GetEncoding("us-ascii",
        EncoderFallback.ExceptionFallback, DecoderFallback.ExceptionFallback);
    private string charset = "ascii";
    private int fields;
    private long work;

    // 未实现 Python struct.error 身份，先与 OSError 严格分离，不能静默回退。
    internal sealed class ShortStructure(int width) : Exception($"unpack requires a buffer of {width} bytes");

    internal static PyMoCatalog Parse(byte[] buffer)
    {
        if (buffer.Length < 4) throw new ShortStructure(4);
        bool little = BinaryPrimitives.ReadUInt32LittleEndian(buffer) switch
        {
            0x950412de => true,
            0xde120495 => false,
            _ => throw new PyOSError("Bad magic number"),
        };
        uint Word(int offset) => little
            ? BinaryPrimitives.ReadUInt32LittleEndian(buffer.AsSpan(offset))
            : BinaryPrimitives.ReadUInt32BigEndian(buffer.AsSpan(offset));
        if (buffer.Length < 20) throw new ShortStructure(16);
        uint major = Word(4) >> 16;
        if (major > 1) throw new PyOSError($"Bad version number {major}");
        uint count = Word(8);
        long source = Word(12), translated = Word(16);
        (long Start, long Length) Entry(long offset)
        {
            if (offset + 8 > buffer.Length) throw new ShortStructure(8);
            return (Word((int)offset + 4), Word((int)offset));
        }
        var catalog = new PyMoCatalog();
        for (uint i = 0; i < count; i++, source += 8, translated += 8)
        {
            // 先检查两张表，再检查字段边界。偏移计算用宽整数，且末端必须留有终止符位置。
            var (key, ksize) = Entry(source);
            var (val, vsize) = Entry(translated);
            if (key + ksize >= buffer.Length || val + vsize >= buffer.Length)
                throw new PyOSError("File is corrupt");
            // 重叠的字段可能反复指向同一大段。限制展开工作量，不把资源限制谎报成缺文件。
            catalog.work += ksize + vsize;
            if (catalog.work > 32 * 1024 * 1024 || i >= 100_000)
                throw new NotSupportedException("catalog exceeds private decoding budget");
            catalog.Decode(buffer.AsSpan((int)key, (int)ksize), buffer.AsSpan((int)val, (int)vsize));
        }
        return catalog;
    }

    private static string Read(Encoding encoding, ReadOnlySpan<byte> bytes)
    {
        try { return encoding.GetString(bytes); }
        catch (DecoderFallbackException error) { throw new PyUnicodeDecodeError(error.Message); }
    }

    private static string Strip(string text)
    {
        int start = 0, end = text.Length;
        while (start < end && PyUnicodeWhitespace.Is(text[start])) start++;
        while (start < end && PyUnicodeWhitespace.Is(text[end - 1])) end--;
        return text[start..end];
    }

    // 元数据逐行按 UTF-8 读；charset 只在消息解码时使用。缺少固定字段是 IndexError，
    // 不能跳过坏规则，也不能把 nplurals 当作索引的取模上限。
    private void Metadata(ReadOnlySpan<byte> text)
    {
        static string Second(string value, string separator)
        {
            int first = value.IndexOf(separator, StringComparison.Ordinal);
            if (first < 0) throw new PyIndexError("list index out of range");
            int from = first + separator.Length;
            int end = value.IndexOf(separator, from, StringComparison.Ordinal);
            return end < 0 ? value[from..] : value[from..end];
        }
        foreach (var part in text.Split((byte)'\n'))
        {
            string line = Strip(Read(Utf8, text[part]));
            int colon = line.IndexOf(':');
            if (colon < 0) continue;
            string field = Strip(line[..colon]).ToLowerInvariant();
            string value = Strip(line[(colon + 1)..]);
            if (field == "content-type") charset = Second(value, "charset=");
            if (field == "plural-forms")
                rule = PyPluralRule.Parse(Second(Second(value, ";"), "plural="));
        }
    }

    private void Decode(ReadOnlySpan<byte> key, ReadOnlySpan<byte> text)
    {
        if (key.IsEmpty) Metadata(text);
        int separator = key.IndexOf((byte)0);
        if (separator >= 0 && key[(separator + 1)..].Contains((byte)0))
            throw new PyValueError("too many values to unpack (expected 2)");
        Encoding encoding = charset.ToLowerInvariant() switch
        {
            "utf-8" or "utf8" => Utf8,
            "iso-8859-1" or "latin1" => Encoding.Latin1,
            "" or "us-ascii" or "ascii" => Ascii,
            _ => throw new NotSupportedException("catalog charset outside private subset"),
        };
        if (separator < 0)
        {
            messages[Read(encoding, key)] = Read(encoding, text);
            return;
        }
        string name = Read(encoding, key[..separator]);
        int index = 0;
        foreach (var part in text.Split((byte)0))
        {
            // 每个复数索引都会重新散列同一键，不能只计算原始记录的字节数。
            work += separator;
            if (++fields > 200_000 || work > 32 * 1024 * 1024)
                throw new NotSupportedException("plural fields exceed private decoding budget");
            plurals[(name, index++)] = Read(encoding, text[part]);
        }
    }

    // 只有 gettext/pgettext 先查单数表。空译文也是命中；越界索引才继续下一目录。
    internal string? Lookup(string key, BigInteger? count)
    {
        if (count == null && messages.TryGetValue(key, out string? message)) return message;
        BigInteger n = count ?? BigInteger.One;
        BigInteger index = rule?.Apply(n) ?? (n.IsOne ? 0 : 1);
        return index >= 0 && index <= int.MaxValue && plurals.TryGetValue((key, (int)index), out string? text)
            ? text : null;
    }
}

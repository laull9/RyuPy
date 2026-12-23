// 原私有 strict UTF-8 逐字节CP对照核心的产品化：完整/增量消费量与错误区间共用；另支持无状态ASCII/Latin-1。
using System;
using System.Buffers;
using System.Text;
using System.Text.Unicode;

namespace RyuPy.Runtime;

internal enum PyCodecKind { Utf8, Ascii, Latin1 }

internal static class PyCodecDecoder
{
    private static readonly UTF8Encoding StrictUtf8 = new(false, true);

    private static string Valid(PyCodecKind kind, ReadOnlySpan<byte> input) =>
        kind == PyCodecKind.Utf8 ? StrictUtf8.GetString(input)
        : kind == PyCodecKind.Ascii ? Encoding.ASCII.GetString(input) : Encoding.Latin1.GetString(input);

    internal static (string Text, int Consumed) Decode(PyCodecKind kind, ReadOnlySpan<byte> data, bool final, string errors)
    {
        // 成功路径不解析错误策略；CP也只在真实失败后才查找处理器。
        if (kind == PyCodecKind.Latin1 || (kind == PyCodecKind.Ascii
                ? data.IndexOfAnyInRange((byte)128, byte.MaxValue) < 0 : Utf8.IsValid(data)))
            return (Valid(kind, data), data.Length);

        int offset = 0, copied = 0;
        StringBuilder? output = null;
        while (offset < data.Length)
        {
            var tail = data[offset..];
            int width;
            string reason;
            if (kind == PyCodecKind.Ascii)
            {
                if (tail[0] < 128) { offset++; continue; }
                width = 1; reason = "ordinal not in range(128)";
            }
            else
            {
                var state = Rune.DecodeFromUtf8(tail, out _, out width);
                if (state == OperationStatus.Done) { offset += width; continue; }
                // 复用已验证Python非终结规则：ED A0..BF两字节的坏范围延后至第三字节或final。
                if (!final && (state == OperationStatus.NeedMoreData
                    || (tail.Length == 2 && tail[0] == 0xed && tail[1] is >= 0xa0 and <= 0xbf)))
                    break;
                reason = state == OperationStatus.NeedMoreData ? "unexpected end of data"
                    : tail[0] is < 0xc2 or > 0xf4 ? "invalid start byte" : "invalid continuation byte";
            }
            if (errors == "strict") throw (PyBaseException)PyErrors.PrepareRaise(
                new Failure(kind == PyCodecKind.Ascii ? "ascii" : "utf-8", new PyBytes(data.ToArray()), offset, offset + width, reason));
            if (errors is not ("replace" or "ignore"))
            {
                PyBaseException failure = errors is "backslashreplace" or "surrogateescape" or "surrogatepass"
                    or "namereplace" or "xmlcharrefreplace"
                    ? new PyNotImplementedError("native codec decode: unsupported error handler '" + errors + "'")
                    : new PyLookupError("unknown error handler name '" + errors + "'");
                throw (PyBaseException)PyErrors.PrepareRaise(failure);
            }
            output ??= new StringBuilder();
            output.Append(Valid(kind, data[copied..offset]));
            if (errors == "replace") output.Append('\ufffd');
            offset += width;
            copied = offset;
        }
        return (output is null ? Valid(kind, data[..offset]) : output.Append(Valid(kind, data[copied..offset])).ToString(), offset);
    }

    internal sealed class Failure : PyUnicodeDecodeError
    {
        internal Failure(string encoding, PyBytes bytes, int start, int end, string reason)
            : base("UnicodeDecodeError", "", [encoding, bytes, (long)start, (long)end, reason])
        {
            PyMessage = end == start + 1
                ? FormattableString.Invariant($"'{encoding}' codec can't decode byte 0x{bytes.Bytes[start]:x2} in position {start}: {reason}")
                : FormattableString.Invariant($"'{encoding}' codec can't decode bytes in position {start}-{end - 1}: {reason}");
        }
        public override string PyMessage { get; }
        internal object? Field(string name) => name switch
        {
            "encoding" => Args[0], "object" => Args[1], "start" => Args[2], "end" => Args[3], "reason" => Args[4],
            _ => throw new PyAttributeError($"'{PyTypeName}' object has no attribute '{name}'"),
        };
    }
}

// 真实前缀状态仅在整个操作成功后提交；错误不覆盖上一可恢复快照。
internal sealed class PyCodecDecoderState(PyCodecKind kind)
{
    private byte[] pending = [];
    internal PyBytes Save() => new((byte[])pending.Clone());
    internal void Restore(PyBytes bytes) { if (kind == PyCodecKind.Utf8) pending = bytes.Span.ToArray(); }
    internal void Reset() => pending = [];
    internal string Decode(object? input, bool final, string errors)
    {
        ReadOnlySpan<byte> bytes = PyBinaryBuffer.Read(input);
        ReadOnlySpan<byte> joined = pending.Length == 0 ? bytes : [.. pending, .. bytes];
        var result = PyCodecDecoder.Decode(kind, joined, final, errors);
        pending = joined[result.Consumed..].ToArray();
        return result.Text;
    }
}

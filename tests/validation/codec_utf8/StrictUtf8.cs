// 只在隔离验证程序集内运行。尚不公开 CodecInfo、注册表或 errors 参数。
using System;
using System.Buffers;
using System.Text;
using System.Text.Unicode;
using RyuPy.Runtime;
using static System.FormattableString;

namespace Utf8Prototype;

internal static class StrictUtf8
{
    private static readonly UTF8Encoding Strict = new(false, true);

    // 私有类型仅保留异常五元参数和文本；不改运行时全局异常绑定。
    private sealed class EncodeError(object input, int start, int end, char invalid)
        : PyUnicodeEncodeError("UnicodeEncodeError", "",
            ["utf-8", input, (long)start, (long)end, "surrogates not allowed"])
    {
        public override string PyMessage => end == start + 1
            ? Invariant($"'utf-8' codec can't encode character '\\u{(int)invalid:x4}' in position {start}: surrogates not allowed")
            : Invariant($"'utf-8' codec can't encode characters in position {start}-{end - 1}: surrogates not allowed");
    }

    private sealed class DecodeError(PyBytes bytes, int start, int end, string reason)
        : PyUnicodeDecodeError("UnicodeDecodeError", "", ["utf-8", bytes, (long)start, (long)end, reason])
    {
        public override string PyMessage => end == start + 1
            ? Invariant($"'utf-8' codec can't decode byte 0x{bytes.Bytes[start]:x2} in position {start}: {reason}")
            : Invariant($"'utf-8' codec can't decode bytes in position {start}-{end - 1}: {reason}");
    }

    internal static (PyBytes Data, int Consumed) Encode(object input)
    {
        string text = PyStringLayout.RequireRaw(input);
        int count = 0;
        for (int offset = 0; offset < text.Length; count++)
        {
            int width = PyText.CodePointWidth(text, offset);
            if (width == 1 && char.IsSurrogate(text[offset]))
            {
                int end = offset + 1;
                while (end < text.Length && char.IsSurrogate(text[end]) && PyText.CodePointWidth(text, end) == 1)
                    end++;
                throw new EncodeError(input, count, count + (end - offset), text[offset]);
            }
            offset += width;
        }
        return (new PyBytes(Strict.GetBytes(text)), count);
    }

    internal static (string Text, int Consumed) Decode(ReadOnlySpan<byte> data, bool final)
    {
        // 不经过替换解码；仅在非完整输入上计算首个错误范围或可保留后缀。
        if (Utf8.IsValid(data)) return (Strict.GetString(data), data.Length);
        int offset = 0;
        while (offset < data.Length)
        {
            var tail = data[offset..];
            var result = Rune.DecodeFromUtf8(tail, out _, out int size);
            if (result == OperationStatus.Done)
            {
                offset += size;
                continue;
            }
            // CPython 的非终结解码延迟判断 ED A0..BF 这两个字节，直到再读一字节或收到 final。
            if (!final && (result == OperationStatus.NeedMoreData ||
                (tail.Length == 2 && tail[0] == 0xed && tail[1] is >= 0xa0 and <= 0xbf)))
                break;
            string reason = result == OperationStatus.NeedMoreData ? "unexpected end of data"
                : tail[0] is < 0xc2 or > 0xf4 ? "invalid start byte" : "invalid continuation byte";
            throw new DecodeError(new PyBytes(data.ToArray()), offset, offset + size, reason);
        }
        return (Strict.GetString(data[..offset]), offset);
    }
}

// 只在一次操作完全成功后提交新状态。失败时保留原前缀，而非把坏的输入写回。
internal sealed class Incremental
{
    private byte[] pending = [];
    internal PyBytes Save() => new((byte[])pending.Clone());
    internal void Restore(PyBytes snapshot) => pending = snapshot.Span.ToArray();
    internal void Reset() => pending = [];
    internal string Decode(object input, bool final)
    {
        ReadOnlySpan<byte> bytes = PyBinaryBuffer.Read(input);
        ReadOnlySpan<byte> joined = pending.Length == 0 ? bytes : [.. pending, .. bytes];
        var result = StrictUtf8.Decode(joined, final);
        pending = joined[result.Consumed..].ToArray();
        return result.Text;
    }
}

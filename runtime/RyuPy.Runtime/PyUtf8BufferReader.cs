// 精确 BytesIO 的分块 UTF-8 解码。保留尾部未完整字节、通用换行的未决 CR 和尚未交付的标量。
// 不支持不透明 tell cookie；seek(0) 会抛弃读前缓存但绝不倒退外部 BytesIO 的独立读取。
#if NATIVE_UTF8_BUFFER
using System;
using System.IO;
using System.Text;
namespace RyuPy.Runtime;

internal sealed class PyUtf8BufferReader
{
    private byte[] tail = [];
    private string text = "";
    private int at, newlineKinds;
    private bool cr;
    private double ratio;
    internal bool HasBuffered => at < text.Length || cr || tail.Length != 0;
    internal void Reset() { tail = []; text = ""; at = newlineKinds = 0; cr = false; ratio = 0; }
    internal object Newlines => newlineKinds switch
    {
        0 => PyNone.Instance, 1 => "\r", 2 => "\n", 4 => "\r\n", 3 => new PyTuple(["\r", "\n"]),
        5 => new PyTuple(["\r", "\r\n"]), 6 => new PyTuple(["\n", "\r\n"]), _ => new PyTuple(["\r", "\n", "\r\n"]),
    };

    internal string Read(MemoryStream source, long count, string? newline)
    {
        var result = new StringBuilder();
        if (count < 0)
        {
            bool hasPrefix = at < text.Length;
            if (hasPrefix) result.Append(text, at, text.Length - at);
            Fill(source, long.MaxValue, true, newline);
            string answer = hasPrefix ? result.Append(text).ToString() : text;
            text = ""; at = 0;
            return answer;
        }
        while (count > 0)
        {
            if (at == text.Length)
            {
                long hint = (long)Math.Min(int.MaxValue, Math.Max(8192, count * Math.Max(1.0, ratio)));
                if (!Fill(source, hint, false, newline) && at == text.Length) break;
                if (at == text.Length) continue;
            }
            int start = at;
            while (at < text.Length && count > 0) { at += PyText.CodePointWidth(text, at); count--; }
            result.Append(text, start, at - start);
        }
        return result.ToString();
    }

    private bool Fill(MemoryStream source, long limit, bool final, string? newline)
    {
        int n = checked((int)Math.Min(limit, Math.Max(0, source.Length - source.Position)));
        byte[] bytes = new byte[checked(n + tail.Length)]; tail.CopyTo(bytes, 0);
        if (n != 0) source.ReadExactly(bytes.AsSpan(tail.Length));
        // 增量解码器只在成功返回后换代缓冲。若本次字节非法，旧尾字节仍须在下一次
        // read 再次参与解码，但这轮新取的字节已经使原始 BytesIO 的游标前进。
        byte[] nextTail = [];
        if (n == 0) final = true;
        // 只对实际缓冲区解码；错误也消耗已预取的字节但不伪造成功的字符。
        int end = bytes.Length;
        for (int i = 0; i < end;)
        {
            int first = bytes[i], width = first < 128 ? 1 : first is >= 0xc2 and <= 0xdf ? 2
                : first is >= 0xe0 and <= 0xef ? 3 : first is >= 0xf0 and <= 0xf4 ? 4 : 0;
            if (width == 0) throw new DecodeError(bytes, i, i + 1, "invalid start byte");
            for (int j = 1; j < width; j++)
            {
                if (i + j == end)
                {
                    if (final) throw new DecodeError(bytes, i, end, "unexpected end of data");
                    nextTail = bytes[i..]; end = i; break;
                }
                int value = bytes[i + j];
                // ED A0..BF 这个未完整的三字节序列在非 final 模式由 CP 解码器留到下一块，
                // 只有收到第三字节或明确 EOF 时才报告首个字节非法。
                if (!final && first == 0xed && j == 1 && value is >= 0xa0 and <= 0xbf && i + 2 == end)
                { nextTail = bytes[i..]; end = i; break; }
                if (value is < 128 or > 191 || (j == 1 && ((first == 0xe0 && value < 160)
                    || (first == 0xed && value >= 160) || (first == 0xf0 && value < 144) || (first == 0xf4 && value >= 144))))
                    throw new DecodeError(bytes, i, i + j, "invalid continuation byte");
            }
            i += width;
        }
        string decoded = Encoding.UTF8.GetString(bytes, 0, end);
        if (newline is null or "")
        {
            if (cr) { decoded = "\r" + decoded; cr = false; }
            if (!final && decoded.EndsWith('\r')) { cr = true; decoded = decoded[..^1]; }
            for (int i = 0; i < decoded.Length; i++)
            {
                if (decoded[i] == '\n') newlineKinds |= 2;
                else if (decoded[i] == '\r')
                {
                    if (i + 1 < decoded.Length && decoded[i + 1] == '\n') { newlineKinds |= 4; i++; }
                    else newlineKinds |= 1;
                }
            }
            if (newline is null) decoded = decoded.Replace("\r\n", "\n").Replace('\r', '\n');
        }
        tail = nextTail; text = decoded; at = 0;
        if (!final) { long points = PyText.Length(text); ratio = points == 0 ? 0 : (double)n / points; }
        return n != 0;
    }

    private sealed class DecodeError(byte[] bytes, int start, int end, string reason)
        : PyUnicodeDecodeError("UnicodeDecodeError", "", ["utf-8", new PyBytes(bytes), (long)start, (long)end, reason])
    {
        public override string PyMessage => end == start + 1
            ? $"'utf-8' codec can't decode byte 0x{bytes[start]:x2} in position {start}: {reason}"
            : $"'utf-8' codec can't decode bytes in position {start}-{end - 1}: {reason}";
    }
}
#endif

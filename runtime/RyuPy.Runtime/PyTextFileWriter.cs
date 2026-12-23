// 只处理已有文本写入路径，沿用原有的编码、换行和 exact str 准入。
using System;
using System.Collections.Generic;
using System.Text;

namespace RyuPy.Runtime;

internal static class PyTextFileWriter
{
    internal static byte[] Encode(string text, string? newline, Encoding codec, out long count)
    {
        string? replacement = newline switch
        {
            null when Environment.NewLine != "\n" => Environment.NewLine,
            "\r" or "\r\n" => newline,
            _ => null,
        };
        string translated = replacement is null ? text : text.Replace("\n", replacement);
        if (codec.GetType() == typeof(UTF8Encoding) && codec.EncoderFallback is EncoderExceptionFallback)
        {
            // .NET Replace 不携带独立代理对边界。仅在实际替换且有边界时修正偏移。
            if (replacement is not null && !ReferenceEquals(text, translated) && PyUnicodePoints.Has(text))
            {
                var splits = new List<int>();
                int shift = 0;
                for (int i = 0; i < text.Length; i++)
                {
                    if (text[i] == '\n') shift += replacement.Length - 1;
                    else if (char.IsHighSurrogate(text[i]) && PyUnicodePoints.IsSplit(text, i)) splits.Add(i + shift);
                }
                translated = PyUnicodePoints.WithSplits(translated, splits);
            }
            // 错误坐标以实际编码的文本计，成功返回值按翻译前的 Python 码点数计。
            count = StrictLength(translated, translated, file: true) - (translated.Length - text.Length);
        }
        else count = PyText.Length(text);
        return codec.GetBytes(translated);
    }

    // 交给宿主之前检查完整写入项；文件在本步前已翻译换行，避免替换、半写和相邻独立代理项合并。
    internal static long StrictLength(object item, string text, bool file = false)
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
                if (file) throw new EncodingFailure(text, count, count + (end - offset), text[offset]);
                throw new InvalidText(item, count, count + (end - offset), text[offset]);
            }
            offset += width;
        }
        return count;
    }

    // 文件仍通过既有 PyIO.Guard 映射且只创建全新 Python 异常，不携带旧异常或绑定。
    internal sealed class EncodingFailure(string text, int start, int end, char invalid) : ArgumentException
    {
        internal PyUnicodeEncodeError Map() => new InvalidText(text, start, end, invalid);
    }

    private sealed class InvalidText(object item, int start, int end, char invalid)
        : PyUnicodeEncodeError("UnicodeEncodeError", "",
            ["utf-8", item, (long)start, (long)end, "surrogates not allowed"])
    {
        public override string PyMessage => end == start + 1
            ? FormattableString.Invariant($"'utf-8' codec can't encode character '\\u{(int)invalid:x4}' in position {start}: surrogates not allowed")
            : FormattableString.Invariant($"'utf-8' codec can't encode characters in position {start}-{end - 1}: surrogates not allowed");
    }
}

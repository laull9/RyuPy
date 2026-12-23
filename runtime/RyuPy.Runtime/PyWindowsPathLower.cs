// Windows pathlib 的词法等价键：固定UCD15.0.0默认lower，不改变原路径、宿主文件系统或全局str.lower。
using System;
using System.Text;

namespace RyuPy.Runtime;

internal static class PyWindowsPathLower
{
    internal static string Key(string text)
    {
        // 普通ASCII路径不读取Unicode表；已小写的文本直接复用。
        bool upper = false;
        foreach (char c in text)
        {
            if (c > 0x7f) return UnicodeKey(text);
            upper |= c is >= 'A' and <= 'Z';
        }
        if (!upper) return text;
        return string.Create(text.Length, text, static (destination, source) =>
        {
            for (int i = 0; i < source.Length; i++)
            {
                char c = source[i];
                destination[i] = c is >= 'A' and <= 'Z' ? (char)(c + ('a' - 'A')) : c;
            }
        });
    }

    private static string UnicodeKey(string text)
    {
        bool split = PyUnicodePoints.Has(text);
        var output = new StringBuilder(text.Length);
        bool precedingCased = false;
        for (int offset = 0; offset < text.Length;)
        {
            int point = ReadPoint(text, offset, out int width);
            offset += width;
            // SpecialCasing的唯一默认一对多小写与无语言条件Final_Sigma。
            if (point == 0x130)
            {
                Append(output, 0x69, split);
                Append(output, 0x307, split);
            }
            else if (point == 0x3a3)
            {
                Append(output, precedingCased && !FollowingCased(text, offset) ? 0x3c2 : 0x3c3, split);
            }
            else
            {
                Append(output, point + Lookup(PyWindowsPathLowerTables.LowerDelta, point), split);
            }
            // 上下文使用原始码点而非已经小写的结果；Case_Ignorable优先于Cased。
            int properties = Properties(point);
            if ((properties & 2) == 0) precedingCased = (properties & 1) != 0;
        }
        string result = output.ToString();
        return split ? PyUnicodePoints.FromPoints(result) : result;
    }

    private static bool FollowingCased(string text, int offset)
    {
        while (offset < text.Length)
        {
            int point = ReadPoint(text, offset, out int width);
            offset += width;
            int properties = Properties(point);
            if ((properties & 2) == 0) return (properties & 1) != 0;
        }
        return false;
    }

    private static int ReadPoint(string text, int offset, out int width)
    {
        width = PyText.CodePointWidth(text, offset);
        return width == 2 ? char.ConvertToUtf32(text, offset) : text[offset];
    }

    private static void Append(StringBuilder output, int point, bool split)
    {
        // 原来是独立代理码点时，连续UTF16码元不能被偷偷合并为一个标量。
        if (split) output.Append((char)(point >> 16)).Append((char)point);
        else if (point <= 0xffff) output.Append((char)point);
        else output.Append(char.ConvertFromUtf32(point));
    }

    private static int Properties(int point) => Lookup(PyWindowsPathLowerTables.CaseProperties, point);

    private static int Lookup(int[] table, int point)
    {
        int low = 0, high = table.Length / 3 - 1;
        while (low <= high)
        {
            int middle = low + (high - low) / 2, at = middle * 3;
            if (point < table[at]) high = middle - 1;
            else if (point > table[at + 1]) low = middle + 1;
            else return table[at + 2];
        }
        return 0;
    }
}

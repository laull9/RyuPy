// 仅处理 CPython 3.12.13 默认地区名表的纯字符串操作；不是 locale 模块或系统区域设置。
using System;
using System.Collections.Generic;
using System.Text;

namespace RyuPy.Runtime;

internal static class PyLocaleNames
{
    // 与 locale.normalize 的四轮查表顺序一致。未知名字必须原样返回，不能丢掉大小写、
    // 多余的点、空修饰符或冒号；只有查表时才把冒号当作点。
    internal static string Normalize(string name)
    {
        string input = Lower(name).Replace(':', '.');
        string modifier = TakeSuffix(ref input, '@');
        string encoding = TakeSuffix(ref input, '.');
        if (modifier.Length != 0) modifier = modifier[1..];
        if (encoding.Length != 0) encoding = encoding[1..];
        TakeSuffix(ref encoding, '.');
        string encoded = encoding.Length == 0 ? input : input + "." + Compact(encoding);
        string suffix = modifier.Length == 0 ? "" : "@" + modifier;
        if (PyLocaleAliases.Locale(encoded + suffix) is string full) return full;
        if (modifier.Length != 0 && PyLocaleAliases.Locale(encoded) is string noModifier)
        {
            int at = noModifier.IndexOf('@');
            if (at < 0) return AddModifier(noModifier, modifier);
            if (Lower(noModifier[(at + 1)..]) == modifier) return noModifier;
        }

        if (encoding.Length == 0) return name;
        if (PyLocaleAliases.Locale(input + suffix) is string noEncoding)
        {
            string declared = TakeSuffix(ref noEncoding, '@');
            return ReplaceEncoding(noEncoding, encoding) + declared;
        }
        if (modifier.Length != 0 && PyLocaleAliases.Locale(input) is string bare)
        {
            string declared = TakeSuffix(ref bare, '@');
            if (declared.Length == 0) return AddModifier(ReplaceEncoding(bare, encoding), modifier);
            if (Lower(declared) == suffix) return ReplaceEncoding(bare, encoding) + declared;
        }
        return name;
    }

    // gettext._expand_lang：保留分隔符即保留空字段。修饰符、地区、编码分别对应 4、2、1。
    // 这里只列候选；去重、在 C 处终止以及探测文件均属于 find。
    internal static List<string> Expand(string name)
    {
        string language = Normalize(name);
        string modifier = TakeSuffix(ref language, '@');
        string codeset = TakeSuffix(ref language, '.');
        string territory = TakeSuffix(ref language, '_');
        int mask = (modifier.Length == 0 ? 0 : 4) | (territory.Length == 0 ? 0 : 2)
            | (codeset.Length == 0 ? 0 : 1);
        List<string> result = [];
        for (int i = mask; i >= 0; i--)
        {
            if ((i & ~mask) != 0) continue;
            result.Add(language + ((i & 2) != 0 ? territory : "")
                + ((i & 1) != 0 ? codeset : "") + ((i & 4) != 0 ? modifier : ""));
        }
        return result;
    }

    private static string TakeSuffix(ref string text, char separator)
    {
        int index = text.IndexOf(separator);
        if (index < 0) return "";
        string tail = text[index..];
        text = text[..index];
        return tail;
    }

    private static string Compact(string value) => value.Replace("-", "").Replace("_", "");

    private static string AddModifier(string code, string modifier)
    {
        if (modifier == "euro")
        {
            int dot = code.IndexOf('.');
            if (dot < 0) return code + ".ISO8859-15";
            string encoding = code[(dot + 1)..];
            if (encoding is "ISO8859-15" or "UTF-8") return code;
            if (encoding == "ISO8859-1") return code[..dot] + ".ISO8859-15";
        }
        return code + "@" + modifier;
    }

    private static string ReplaceEncoding(string code, string encoding)
    {
        TakeSuffix(ref code, '.');
        // encodings.normalize_encoding 合并标点，只保留 ASCII。非 ASCII 字母数字
        // 不输出，但会结束待合并的标点段，不能简单地先过滤掉。
        StringBuilder normalized = new();
        bool punct = false;
        foreach (Rune rune in encoding.EnumerateRunes())
        {
            if (rune.Value != '.' && !PyTextAlnum.Contains(rune.Value)) { punct = true; continue; }
            if (punct && normalized.Length != 0) normalized.Append('_');
            if (rune.IsAscii) normalized.Append((char)rune.Value);
            punct = false;
        }
        string key = normalized.ToString();
        string codec = PyLocaleAliases.Codec(key) ?? key;
        string lowered = Lower(codec);
        return code + "." + (PyLocaleAliases.Encoding(lowered) ?? PyLocaleAliases.Encoding(Compact(lowered)) ?? codec);
    }

    // 不能依赖宿主 ICU 或当前区域。按 Unicode 15 的原始码点判定词尾 Σ；
    // 保留孤立代理码元，并处理唯一的多码点小写映射 İ。
    private static string Lower(string text)
    {
        StringBuilder output = new(text.Length);
        bool afterCased = false;
        for (int i = 0; i < text.Length;)
        {
            int cp = ReadPoint(text, ref i);
            (int mapped, int context) = LowerFacts(cp);
            if (cp == 'Σ' && afterCased && !BeforeCased(text, i)) mapped = 'ς';
            if (mapped <= 0xffff) output.Append((char)mapped);
            else output.Append(char.ConvertFromUtf32(mapped));
            if (cp == 'İ') output.Append('\u0307');
            if (context != 2) afterCased = context == 1;
        }
        return output.ToString();
    }

    private static int ReadPoint(string text, ref int i)
    {
        if (char.IsSurrogatePair(text, i))
        {
            int value = char.ConvertToUtf32(text, i);
            i += 2;
            return value;
        }
        return text[i++];
    }

    private static bool BeforeCased(string text, int i)
    {
        while (i < text.Length)
        {
            int context = LowerFacts(ReadPoint(text, ref i)).Context;
            if (context != 2) return context == 1;
        }
        return false;
    }

    private static (int Mapped, int Context) LowerFacts(int cp)
    {
        int[] ranges = PyLocaleLowerData.Ranges;
        int lo = 0, hi = ranges.Length / 4 - 1;
        while (lo <= hi)
        {
            int mid = (lo + hi) / 2;
            int p = 4 * mid;
            if (cp < ranges[p]) hi = mid - 1;
            else if (cp > ranges[p + 1]) lo = mid + 1;
            else return (cp + ranges[p + 2], ranges[p + 3]);
        }
        return (cp, 0);
    }
}

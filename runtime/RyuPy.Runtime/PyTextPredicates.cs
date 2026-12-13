// 零参文本判定共用存在性与参数绑定；标识符使用固定 Python 码点表而非宿主分类。
namespace RyuPy.Runtime;

internal static class PyTextPredicates
{
    internal static bool Has(string name) => name is "isspace" or "isalnum" or "isidentifier";

    internal static bool Invoke(string text, object?[] args, string[] names, string method)
    {
        if (names.Length != 0) throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError($"str.{method}() takes no keyword arguments"));
        if (args.Length != 0) throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError($"str.{method}() takes no arguments ({args.Length} given)"));
        return method switch
        {
            "isspace" => PyUnicodeWhitespace.All(text),
            "isalnum" => PyTextAlnum.All(text),
            "isidentifier" => IsIdentifier(text),
            _ => throw new PyRuntimeError("unknown text predicate"),
        };
    }

    internal static bool IsIdentifier(string text)
    {
        for (int offset = 0; offset < text.Length;)
        {
            char ch = text[offset];
            if (ch <= 127)
            {
                if (!(ch == '_' || char.IsAsciiLetter(ch) || offset != 0 && char.IsAsciiDigit(ch)))
                    return false;
                offset++;
                continue;
            }
            // 同样的 UTF-16 序列也可能是两个独立代理项，不能强制合并。
            int width = PyText.CodePointWidth(text, offset);
            int point = width == 2 ? char.ConvertToUtf32(text, offset) : ch;
            int mask = offset == 0 ? 2 : 1;
            if ((State(point) & mask) == 0) return false;
            offset += width;
        }
        return text.Length != 0;
    }

    // 只查非 ASCII，第一条从 U+0080 开始；寻找不大于当前码点的最后一条。
    private static int State(int point)
    {
        var changes = PyIdentifierData.Changes;
        int lo = 0, hi = changes.Length;
        while (lo + 1 < hi)
        {
            int mid = (lo + hi) / 2;
            if ((changes[mid] >> 2) <= point) lo = mid;
            else hi = mid;
        }
        return changes[lo] & 3;
    }
}

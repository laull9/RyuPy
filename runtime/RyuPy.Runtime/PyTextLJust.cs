// 只承诺精确本地 str 的 ljust；保码点宽度与既有代理边界，不扩 __index__/派生布局。
using System;
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyTextLJust
{
    internal static string Invoke(string text, object?[] args, string[] names)
    {
        if (names.Length != 0) throw Own(new PyTypeError("str.ljust() takes no keyword arguments"));
        if (args.Length < 1) throw Own(new PyTypeError("ljust expected at least 1 argument, got 0"));
        if (args.Length > 2) throw Own(new PyTypeError($"ljust expected at most 2 arguments, got {args.Length}"));

        object? widthObject = args[0];
        object? fillObject = args.Length == 2 ? args[1] : " ";
        GuardForeign(widthObject);
        long width = widthObject switch
        {
            bool flag => flag ? 1 : 0,
            int number => number,
            long number => number,
            BigInteger number when number >= long.MinValue && number <= long.MaxValue => (long)number,
            BigInteger => throw Own(new PyOverflowError("Python int too large to convert to C ssize_t")),
            _ => throw Own(new PyTypeError($"'{PyRepr.TypeName(widthObject)}' object cannot be interpreted as an integer")),
        };
        GuardForeign(fillObject);
        if (fillObject is PyStringInstance)
            throw Own(new PyNotImplementedError("str.ljust: str subclass fill character is not supported"));
        if (fillObject is not string fill)
            throw Own(new PyTypeError($"The fill character must be a unicode character, not {PyRepr.TypeName(fillObject)}"));
        if (PyText.Length(fill) != 1)
            throw Own(new PyTypeError("The fill character must be exactly one character long"));

        int padding = Measure(text, fill, width);
        if (padding == 0) return text;
        // pad 的正结果不借用传入 fill 的对象身份；空源+一次填充是唯一需要单独复制的情形。
        if (text.Length == 0 && padding == 1) return new string(fill.AsSpan());
        return PyUnicodePoints.Concat(text, PyUnicodePoints.Repeat(fill, padding));
    }

    // 仅真实宽度/单码点 fill 已验证后测量；纯算术可检极限，不执行巨大分配。
    internal static int Measure(string text, string fill, long width)
    {
        long length = PyText.Length(text);
        if (width <= length) return 0;
        long padding = width - length;
        if (padding > PyTextExpandTabs.MaxLength) throw Capacity();
        long units = text.Length + padding * fill.Length;
        if (units > PyTextExpandTabs.MaxLength) throw Capacity();

        // 现有 Concat 在 split 元数据/跨段独立代理相邻时使用两UTF16单元/码点的 Points 中间串。
        // 不改变那个表示或绕过容量；连该中间串也须先证明可表示。
        bool sensitive = PyUnicodePoints.Has(text) || (text.Length != 0
            && char.IsHighSurrogate(text[^1]) && char.IsLowSurrogate(fill[0]));
        if (sensitive && width > PyTextExpandTabs.MaxLength / 2) throw Capacity();
        return (int)padding;
    }

    internal static void GuardForeign(object? value)
    {
        if (value is IPyForeignObject || value is PyInstance { ForeignInstance: not null })
            throw Own(new PyNotImplementedError("str.ljust: foreign values are not supported"));
    }

    private static PyNotImplementedError Capacity() =>
        Own(new PyNotImplementedError("str.ljust: result exceeds managed string capacity"));

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);
}

// filter 只在构造时获取迭代器；判定及其异常发生在消费对应元素之后。
using System;

namespace RyuPy.Runtime;

internal sealed class PyFilter : PyToolIterator
{
    private static readonly Lazy<PyNativeType> NativeType = new(() => new PyNativeType(
        "filter", "builtins", Create, value => value is PyFilter));
    private readonly object? predicate;
    private readonly IPyIterator source;
    private object? current;

    private PyFilter(object? predicate, IPyIterator source)
    { this.predicate = predicate; this.source = source; }

    internal static PyNativeType Type => NativeType.Value;
    public override string TypeName => "filter";

    internal static object Create(object?[] args, string[] names, object?[] values)
    {
        _ = Type;
        if (names.Length != 0) throw new PyTypeError("filter() takes no keyword arguments");
        if (args.Length != 2) throw new PyTypeError($"filter expected 2 arguments, got {args.Length}");
        return new PyFilter(args[0], PyIter.Create(args[1]));
    }

    internal object? Next(object? fallback = null, bool hasFallback = false)
    {
        try
        {
            while (true)
            {
                // 回调与真值协议可重入同一游标，外层候选必须保留在本帧。
                object? item = ReadItem(source);
                object? result = predicate is null or PyNone
                    ? item : PyOps.CallValue(predicate, [item], [], []);
                if (PyOps.Truthy(result)) return item;
            }
        }
        catch (PyStopIteration) when (hasFallback) { return fallback; }
    }

    public override bool MoveNext()
    {
        current = null;
        try { current = Next(); return true; }
        catch (PyStopIteration) { return false; }
    }

    public override object? Current() => current;
    public override object? GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__next__" => PyNativeFunctions.Create(name, [], [], 0, _ => Next()),
        _ => base.GetAttr(name),
    };
}

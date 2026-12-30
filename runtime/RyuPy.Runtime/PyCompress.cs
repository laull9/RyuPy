// compress 先消费数据，再消费选择器，最后求真；任何异常都不永久关闭游标。
using System;

namespace RyuPy.Runtime;

internal sealed class PyCompress : PyToolIterator
{
    private static readonly Lazy<PyNativeType> NativeType = new(() => PyNativeType.DefineIterator<PyCompress>(
        "compress", "itertools", Create));
    private readonly IPyIterator data;
    private readonly IPyIterator selectors;
    private object? current;

    private PyCompress(IPyIterator data, IPyIterator selectors)
    { this.data = data; this.selectors = selectors; }

    internal static PyNativeType Type => NativeType.Value;
    public override string TypeName => "itertools.compress";

    private static PyCompress Create(object?[] args, string[] names, object?[] values)
    {
        // 绑定全部完成后才能调用用户 __iter__；保留 CP 的缺参优先级。
        int total = args.Length + names.Length;
        if (total > 2) throw new PyTypeError($"compress() takes at most 2 arguments ({total} given)");
        int dataIndex = Array.IndexOf(names, "data");
        int selectorsIndex = Array.IndexOf(names, "selectors");
        if (args.Length == 0 && dataIndex < 0)
            throw new PyTypeError("compress() missing required argument 'data' (pos 1)");
        if (args.Length < 2 && selectorsIndex < 0)
            throw new PyTypeError("compress() missing required argument 'selectors' (pos 2)");

        // 有且只有两个实参，且两个槽均已填充；因此无未知或重复关键字能到达此处。
        object? first = args.Length > 0 ? args[0] : values[dataIndex];
        object? second = args.Length > 1 ? args[1] : values[selectorsIndex];
        // 本切片只授权纯原生执行域；不让新增迭代器转发外部回调。
        if (PyProvider.Current is not null)
            throw new PyNotImplementedError("itertools.compress with an external provider is not supported");
        IPyIterator dataCursor = LocalCursor(first);
        IPyIterator selectorCursor = LocalCursor(second);
        return new PyCompress(dataCursor, selectorCursor);
    }

    private static IPyIterator LocalCursor(object? value)
    {
        if (IsForeign(value)) throw new PyNotImplementedError("itertools.compress foreign input is not supported");
        IPyIterator cursor = PyIter.Create(value);
        if (cursor is IPyForeignObject || cursor is PyInstanceIterator user && IsForeign(user.Instance))
            throw new PyNotImplementedError("itertools.compress foreign iterator is not supported");
        return cursor;
    }

    private static bool IsForeign(object? value) =>
        value is IPyForeignObject or PyInstance { ForeignInstance: not null };

    internal object? Next(object? fallback = null, bool hasFallback = false)
    {
        try
        {
            while (true)
            {
                // 一轮使用独立局部值，重入时外层已取的数据不受 Current 影响。
                object? item = ReadItem(data);
                object? selector = ReadItem(selectors);
                if (IsForeign(item) || IsForeign(selector))
                    throw new PyNotImplementedError("itertools.compress foreign value is not supported");
                if (PyOps.Truthy(selector)) return item;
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

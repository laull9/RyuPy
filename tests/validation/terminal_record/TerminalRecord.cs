// 临时实验程序集：真正的 PyTuple 子型；不是生产 os 模块的注册。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;

internal sealed class TerminalRecord(object? columns, object? lines) : PyTuple([columns, lines])
{
    internal static readonly PyNativeType Type = new("terminal_size", "os", Construct,
        static obj => obj is TerminalRecord, "tuple");

    static TerminalRecord()
    {
        object tuple = PyType.Get("tuple");
        Type.SetAttr("__base__", tuple);
        Type.SetAttr("__bases__", new PyTuple([tuple]));
        Type.SetAttr("__mro__", new PyTuple([Type, tuple, PyType.Get("object")]));
        Type.SetAttr("n_fields", 2L);
        Type.SetAttr("n_sequence_fields", 2L);
        Type.SetAttr("n_unnamed_fields", 0L);
        Type.SetAttr("__match_args__", new PyTuple(["columns", "lines"]));
    }

    private static object Construct(object?[] args, string[] names, object?[] values)
    {
        int count = args.Length + names.Length;
        if (count > 2) throw new PyTypeError($"structseq() takes at most 2 arguments ({count} given)");
        int index = Array.IndexOf(names, "sequence");
        if (args.Length == 0 && index < 0)
            throw new PyTypeError("structseq() missing required argument 'sequence' (pos 1)");
        if (args.Length > 0 && index >= 0)
            throw new PyTypeError("argument for structseq() given by name ('sequence') and position (1)");
        foreach (string key in names)
            if (key is not ("sequence" or "dict"))
                throw new PyTypeError($"'{key}' is an invalid keyword argument for structseq()");
        if (count == 2)
        {
            object? fields = args.Length == 2 ? args[1] : values[Array.IndexOf(names, "dict")];
            if (fields is not (PyDict or PyDictInstance))
                throw new PyTypeError("os.terminal_size() takes a dict as second arg, if any");
        }
        object? sequence = args.Length > 0 ? args[0] : values[index];
        IPyIterator reader;
        try { reader = PyIter.Create(sequence); }
        catch (PyTypeError) { throw new PyTypeError("constructor requires a sequence"); }
        var items = new List<object?>();
        while (reader.MoveNext()) items.Add(reader.Current());
        if (items.Count != 2)
            throw new PyTypeError($"os.terminal_size() takes a 2-sequence ({items.Count}-sequence given)");
        return new TerminalRecord(items[0], items[1]);
    }

    internal object? Attribute(string name) => name switch
    {
        "columns" => Items[0], "lines" => Items[1], "__class__" => Type,
        "n_fields" or "n_sequence_fields" or "n_unnamed_fields" or "__match_args__" => Type.GetAttr(name),
        "count" or "index" or "__len__" => PyOps.PrepareMethod(this, name),
        "__reduce__" => PyNativeFunctions.Create(name, [], [], 0,
            _ => new PyTuple([Type, new PyTuple([new PyTuple([Items[0], Items[1]]), new PyDict()])])),
        _ => throw Reject(name),
    };

    internal static PyAttributeError Reject(string name) => new(name is "columns" or "lines"
        ? "readonly attribute" : $"'os.terminal_size' object has no attribute '{name}'");

    internal string Display() => $"os.terminal_size(columns={PyRepr.Repr(Items[0])}, lines={PyRepr.Repr(Items[1])})";

    internal static PyFunction HighLevel() => PyNativeFunctions.Create("get_terminal_size",
        ["fallback"], [new PyTuple([80L, 24L])], 0, a =>
        {
            // 只在此隔离测试绑定真实 Linux fd 0-2；绝不向 os 暴露任意 fd 接口。
            Dimensions size = TerminalProbe.Resolve(a[0]!, true, static () => Query);
            return new TerminalRecord(size.Columns, size.Lines);
        });

    private static Dimensions Query(int fd) => fd is >= 0 and <= 2
        ? TerminalProbe.Raw(fd)
        : throw new PyNotImplementedError("private terminal descriptor outside stdio");
}

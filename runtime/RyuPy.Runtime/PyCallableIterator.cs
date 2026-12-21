using System;

namespace RyuPy.Runtime;

/// <summary>iter(callable, sentinel) 的惰性游标。只在真正推进时调用来源。</summary>
internal sealed class PyCallableIterator : PyToolIterator
{
    private static readonly Lazy<PyNativeType> Type = new(() =>
        PyNativeType.DefineIterator<PyCallableIterator>("callable_iterator", "builtins",
            (_, _, _) => throw new PyTypeError("cannot create 'callable_iterator' instances")));

    private object? _callable;
    private object? _sentinel;
    private object? _current;

    internal PyCallableIterator(object callable, object? sentinel)
    {
        _ = Type.Value;
        _callable = callable;
        _sentinel = sentinel;
    }

    public override string TypeName => "callable_iterator";

    public override object? GetAttr(string name) => name == "__next__"
        ? PyNativeFunctions.Create(name, [], [], 0, _ => Next())
        : base.GetAttr(name);

    public override bool MoveNext()
    {
        try { return Advance(out _current); }
        catch (PyStopIteration) { _current = null; return false; }
    }

    public override object? Current() => _current;

    internal object? Next(object? fallback = null, bool hasFallback = false)
    {
        // 显式 next 不借用 bool 步进，保留判断哨兵时传出的异常及其终值。
        try { return Advance(out object? value) ? value : throw new PyStopIteration(); }
        catch (PyStopIteration) when (hasFallback) { return fallback; }
    }

    private bool Advance(out object? current)
    {
        current = null;
        if (_callable is not { } callable) return false;
        object? value;
        try { value = PyOps.CallValue(callable, [], [], []); }
        catch (PyStopIteration) { return Finish(); }
        // 调用方可重入并耗尽游标，此时不能再使用已释放的哨兵或返回外层结果。
        if (_callable is null) return false;
        object? sentinel = _sentinel;
        if (ReferenceEquals(sentinel, value) || PyOps.Compare(PyOps.Eq, sentinel!, value!))
            return Finish();
        current = value;
        return true;
    }

    private bool Finish()
    {
        _callable = _sentinel = _current = null;
        return false;
    }
}

public static partial class PyOps
{
    private static object BuiltinIter(object?[] args, string[] names)
    {
        RejectUnknownKeywords("iter", names);
        if (args.Length == 1)
        {
            if (args[0] is PyMappingProxy proxy) return proxy.Iterate();
            IPyIterator cursor = PyIter.Create(args[0]);
            // 普通对象通过内部适配器完成协议验证；公开 iter 返回用户实际提供的对象。
            if (cursor is PyInstanceIterator adapter) return adapter.Instance;
            return cursor;
        }
        if (args.Length == 2)
        {
            // 普通实例以类型链的 __call__ 槽为准，不能把实例字典同名属性算作可调用。
            object? source = args[0];
            bool callable = source is PyInstance { ForeignInstance: null } instance
                ? instance.Class.TryLookup("__call__", out _, out _)
                : IsCallable(source);
            if (!callable) throw new PyTypeError("iter(v, w): v must be callable");
            return new PyCallableIterator(source!, args[1]);
        }
        throw new PyTypeError(args.Length == 0 ? "iter expected at least 1 argument, got 0"
            : $"iter expected at most 2 arguments, got {args.Length}");
    }
}

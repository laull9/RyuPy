// itertools.tee：各游标只引用所处的单向缓冲段，不保存游标列表或共享头。
// 扔掉慢游标后无需再次调度，前缀就能由 GC 释放；首读成功前绝不发布元素。
using System;
using System.Threading;

namespace RyuPy.Runtime;

internal sealed class PyTeeFunction : PyNativeObject, IPyNativeCallable
{
    public override string TypeName => "builtin_function_or_method";
    public override string PythonRepr() => "<built-in function tee>";
    public override object? GetAttr(string name) => name switch
    {
        "__name__" or "__qualname__" => "tee",
        "__module__" => "itertools",
        _ => throw Missing(name),
    };

    public object Invoke(object?[] args, string[] names, object?[] values)
    {
        if (names.Length != 0) throw new PyTypeError("itertools.tee() takes no keyword arguments");
        if (args.Length == 0) throw new PyTypeError("tee expected at least 1 argument, got 0");
        if (args.Length > 2) throw new PyTypeError($"tee expected at most 2 arguments, got {args.Length}");
        long n = args.Length == 2 ? PySsizeIndex.Convert(args[1]) : 2;
        if (n < 0) throw new PyValueError("n must be >= 0");
        if (n == 0) return new PyTuple([]);
        if (n > Array.MaxLength) throw new PyMemoryError("");
        var result = new object?[(int)n];
        // 3.12.13 的 tee 先取迭代器，再由 _tee 对它取一次迭代器。第二次可能返回
        // 另一对象或抛错。不要在这里调用用户 __copy__ 或错把适配器当作真实实例。
        IPyIterator first = PyIter.Create(args[0]);
        var cursor = PyTee.FromIterable(first is PyInstanceIterator wrapper ? wrapper.Instance : first);
        result[0] = cursor;
        for (int i = 1; i < result.Length; ++i) result[i] = cursor.Fork();
        return new PyTuple(result);
    }
}

internal sealed class PyTee : PyToolIterator
{
    internal static readonly PyNativeType Type = new("_tee", "itertools", Construct, value => value is PyTee);
    // 弱引用可观察这一边界：全部游标取满 57 项时首项仍在；跨到第 58 项才释放前段。
    private const int Capacity = 57;
    private Segment segment;
    private int index;

    private PyTee(Segment segment, int index) { this.segment = segment; this.index = index; }
    internal PyTee Fork() => new(segment, index);
    internal static PyTee FromIterable(object? iterable)
    {
        IPyIterator source = PyIter.Create(iterable);
        return source is PyTee cursor ? cursor.Fork() : new PyTee(new Segment(source), 0);
    }

    private static object Construct(object?[] args, string[] names, object?[] values)
    {
        if (names.Length != 0) throw new PyTypeError("_tee() takes no keyword arguments");
        if (args.Length != 1) throw new PyTypeError($"_tee expected 1 argument, got {args.Length}");
        return FromIterable(args[0]);
    }

    public override string TypeName => "_tee";
    public override object? GetAttr(string name) => name switch
    {
        "__copy__" => PyNativeFunctions.Create(name, [], [], 0, _ => Fork()),
        "__class__" => Type,
        _ => base.GetAttr(name),
    };
    public override object? Current() => segment.Items[index - 1];

    public override bool MoveNext()
    {
        if (index == Capacity)
        {
            segment = segment.Next();
            index = 0;
        }
        // 允许回调重入其他游标读取已经发布的项；只对源迭代器的并发推进报错。
        if (index == Volatile.Read(ref segment.Count) && !segment.Fill(index)) return false;
        index++;
        return true;
    }

    private sealed class Segment(IPyIterator source)
    {
        internal readonly object?[] Items = new object?[Capacity];
        internal int Count;
        private int running;
        private Segment? next;

        internal Segment Next()
        {
            if (Volatile.Read(ref next) is { } ready) return ready;
            var candidate = new Segment(source);
            return Interlocked.CompareExchange(ref next, candidate, null) ?? candidate;
        }

        internal bool Fill(int slot)
        {
            if (Interlocked.Exchange(ref running, 1) != 0)
                throw new PyRuntimeError("cannot re-enter the tee iterator");
            try
            {
                if (slot < Count) return true;
                // 用户迭代器不能使用记住首次耗尽的适配器。耗尽和异常均不计入缓存，
                // 因此另一个游标（乃至当前游标）下次到达前沿时仍可重试。
                if (source is PyInstanceIterator)
                    Items[slot] = ReadItem(source);
                else
                {
                    if (!source.MoveNext()) return false;
                    Items[slot] = source.Current();
                }
                Volatile.Write(ref Count, slot + 1);
                return true;
            }
            catch (PyStopIteration) { return false; }
            finally { Volatile.Write(ref running, 0); }
        }
    }
}

// WeakKeyDictionary 的弱键缓存子集。保留 Python 键哈希、富比较和第一次插入的对象身份。
// 不提供公开 ref / 回调 / 枚举协议；仅内部终结通知解除值的强根，不在终结线程执行 Python。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal sealed class PyWeakKeyDictionary : PyNativeObject
{
    internal static readonly PyNativeType Type = new("WeakKeyDictionary", "weakref", Create,
        static value => value is PyWeakKeyDictionary);
    public override string TypeName => "WeakKeyDictionary";

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);

    private static object Create(object?[] args, string[] names, object?[] values)
    {
        if (args.Length > 1 || names.Length > 1 || names.Length == 1 && (names[0] != "dict" || args.Length != 0))
            throw Own(new PyTypeError("WeakKeyDictionary.__init__() expects an optional dict argument"));
        object? data = args.Length == 1 ? args[0] : names.Length == 1 ? values[0] : null;
        if (data is not (null or PyNone))
            throw Own(new PyNotImplementedError("WeakKeyDictionary initial data is not supported"));
        return new PyWeakKeyDictionary();
    }

    private sealed class Entry(object key, long hash, object? value)
    {
        internal readonly WeakReference<object> Key = new(key);
        internal readonly long Hash = hash;
        internal volatile object? Value = value;
        // 句柄本身必须由活条目保活。若只放在 Release 内，GC 可在其终结前
        // 先回收弱句柄，即使条目仍在字典内也读不到，空闲字典会一直保留值。
        internal WeakReference<Entry>? CleanupHandle;
    }

    // CWT 只将宿主清理通知绑定到原键身份。不可直接把值放入 CWT：
    // d[key] = key 按 Python 语义必须强保活 key，不能被 ephemeron 回收。
    // 同一不自反键可产生多个条目。清理端不改容器结构、不调用户代码、不持有条目。
    private sealed class Release : List<WeakReference<Entry>>
    {
        ~Release()
        {
            foreach (var weak in this)
                if (weak.TryGetTarget(out Entry? entry) && !entry.Key.TryGetTarget(out _))
                    entry.Value = null;
        }
    }

    private readonly ConditionalWeakTable<object, Release> releases = new();
    private readonly List<Entry> entries = new();
    private int version;

    private static bool Supports(object? key)
    {
        if (key is PyStandardStream or PyIOStream or PyWeakKeyDictionary) return true;
        if (key is PyInstance instance && key.GetType() == typeof(PyInstance) &&
            instance.ForeignInstance is null && instance.Class.HasOrdinaryLexicalLayout)
            return instance.Class.HasInstanceDictionary;
        if (key is null or PyNone or PyBaseObject or bool or int or long or System.Numerics.BigInteger
            or double or string or PyList or PyDict or PyTuple or PyRange or PyBytes or PyByteArray)
            return false;
        throw Own(new PyNotImplementedError($"unsupported weak key layout: {PyRepr.TypeName(key)}"));
    }

    private long Count()
    {
        if (entries.RemoveAll(static e => !e.Key.TryGetTarget(out _)) != 0) version++;
        return entries.Count;
    }

    private enum Operation { Get, Read, Set, Delete, Contains }

    private object? Access(Operation op, object? key, object? value = null)
    {
        if (!Supports(key))
        {
            if (op == Operation.Contains) return false;
            throw Own(new PyTypeError($"cannot create weak reference to '{PyRepr.TypeName(key)}' object"));
        }
        long hash = PyHash.Of(key);
        Count();
        for (int i = 0; i < entries.Count; i++)
        {
            Entry current = entries[i];
            if (current.Hash != hash || !current.Key.TryGetTarget(out object? original)) continue;
            int before = version;
            // 比较的是两个不同弱引用的目标，即便原对象相同也要执行其 __eq__。
            bool equal = PyOrdinaryRichComparison.TryCompare(PyOps.Eq, original, key!, out object? result)
                ? PyOps.Truthy(result) : PyHash.Equal(original, key);
            if (version != before) { i = -1; continue; }
            if (!equal) continue;
            try
            {
                if (op == Operation.Contains) return true;
                if (op == Operation.Set) current.Value = value;
                else if (op == Operation.Delete)
                {
                    entries.RemoveAt(i);
                    version++;
                    if (releases.TryGetValue(original, out Release? release))
                    {
                        release.RemoveAll(w => !w.TryGetTarget(out Entry? e) || ReferenceEquals(e, current));
                        if (release.Count == 0) releases.Remove(original);
                    }
                }
                else return current.Value;
                return PyNone.Instance;
            }
            finally { GC.KeepAlive(original); GC.KeepAlive(this); }
        }
        if (op == Operation.Contains) return false;
        if (op == Operation.Get) return value;
        if (op != Operation.Set) throw Own(PyKeyError.ForKey(new MissingReference(key!)));
        var added = new Entry(key!, hash, value);
        added.CleanupHandle = new(added);
        releases.GetValue(key!, static _ => new Release()).Add(added.CleanupHandle);
        entries.Add(added);
        version++;
        GC.KeepAlive(key);
        GC.KeepAlive(this);
        return PyNone.Instance;
    }

    // KeyError.args[0] 是可调用弱引用而非强键；保留异常本身不应阻止键被回收。
    private sealed class MissingReference(object key) : PyNativeObject, IPyNativeCallable
    {
        private readonly WeakReference<object> target = new(key);
        public override string TypeName => "ReferenceType";
        public override object? GetAttr(string name) => name == "__callback__" ? PyNone.Instance : throw Missing(name);
        public object Invoke(object?[] args, string[] names, object?[] values)
        {
            if (args.Length != 0 || names.Length != 0) throw Own(new PyTypeError("weakref expected 0 arguments"));
            return target.TryGetTarget(out object? live) ? live : PyNone.Instance;
        }
    }

    public override object? GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__hash__" => PyNone.Instance,
        "__len__" => PyNativeFunctions.Create(name, [], [], 0, _ => Count()),
        "__contains__" => PyNativeFunctions.Create(name, ["key"], [null], 1, a => Access(Operation.Contains, a[0])),
        "__getitem__" => PyNativeFunctions.Create(name, ["key"], [null], 1, a => Access(Operation.Read, a[0])),
        "__setitem__" => PyNativeFunctions.Create(name, ["key", "value"], [null, null], 2, a => Access(Operation.Set, a[0], a[1])),
        "__delitem__" => PyNativeFunctions.Create(name, ["key"], [null], 1, a => Access(Operation.Delete, a[0])),
        "get" => PyNativeFunctions.Create(name, ["key", "default"], [null, PyNone.Instance], 1, a => Access(Operation.Get, a[0], a[1])),
        "clear" => PyNativeFunctions.Create(name, [], [], 0, _ =>
        {
            entries.Clear();
            releases.Clear();
            version++;
            return PyNone.Instance;
        }),
        _ => throw Missing(name),
    };
}

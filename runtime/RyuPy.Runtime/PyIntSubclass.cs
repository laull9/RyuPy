// 独立冷发布入口的整数派生布局：无普通基类准入、无全局类型登记、无可调默认版本。
#if NATIVE_INT_SUBCLASS
using System;
using System.Collections.Generic;
using System.Numerics;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>只在显式打开被动整数布局的构建可见；不借用普通运行时基类权限。</summary>
    public static object PrepareIntSubclass(string name, object?[] bases) =>
        PyIntSubclass.Begin(name, bases);
}

internal sealed class PyIntSubclass : PyNativeObject, IPyNativeCallable
{
    private static PyType Root => PyType.Get("int");
    private readonly string name;
    private readonly PyTuple bases;
    private readonly PyTuple mro;

    private PyIntSubclass(string name)
    {
        this.name = name;
        bases = new([Root]);
        mro = new([this, Root, PyBaseObject.Type]);
    }

    private enum Phase { Pending, Finalized, Ready, Failed }
    private Phase phase;
    private string? doc;
    private object? module;
    private readonly Dictionary<string, PyFunction> methods = new(StringComparer.Ordinal);

    internal static PyIntSubclass Begin(string name, object?[] bases)
    {
        if (bases is not [var parent] || !ReferenceEquals(parent, Root))
            throw new PyNotImplementedError("int subclass requires the canonical int root");
        var cls = new PyIntSubclass(name);
        if (PyClassNamespaceMetadata.TryGetModule(out object? owner))
            cls.module = owner ?? PyNone.Instance;
        return cls;
    }

    private PyNotImplementedError Reject()
    {
        if (phase != Phase.Ready) phase = Phase.Failed;
        return new PyNotImplementedError("unsupported integer class definition");
    }

    private void Require(Phase expected)
    {
        if (phase != expected) throw Reject();
    }

    // 只在类体完成时解析一次槽，普通整数子类的构造不再反复查字典。
    private PyFunction? allocator;
    internal void Finish()
    {
        Require(Phase.Pending);
        methods.TryGetValue("__new__", out allocator);
        phase = Phase.Finalized;
    }
    internal void Publish() { Require(Phase.Finalized); phase = Phase.Ready; }
    internal bool Contains(string key)
    {
        Require(Phase.Pending);
        return key switch
        {
            "__module__" => module is not null,
            "__qualname__" => true,
            "__doc__" => doc is not null,
            _ => methods.ContainsKey(key),
        };
    }

    public override void SetAttr(string key, object? value)
    {
        Require(Phase.Pending);
        if (key == "__doc__" && value is string text && doc is null && methods.Count == 0)
        {
            doc = text;
            return;
        }
        // 只允许真实函数；绝不把一个任意可调用对象变成特权数值槽。
        if ((key.StartsWith("__", StringComparison.Ordinal) && key is not ("__reduce__" or "__new__")) || key == "type"
            || value is not PyFunction { UsesSuper: false, Env: null } fn || fn.Name != key)
            throw Reject();
        for (int i = 0; i < fn.Signature.HasDefault.Length; i++)
        {
            if (!fn.Signature.HasDefault[i]) continue;
            var d = fn.Defaults[i];
            if (d is not (PyNone or bool or string or PyTuple { Length: 0 }) &&
                !ReferenceEquals(d, PyType.Get("NoneType"))) throw Reject();
        }
        if (!methods.TryAdd(key, fn)) throw Reject();
    }

    // 绑定真实编译函数，保留定义时求值的默认参数和调用时覆盖；不合成返回值。
    private sealed class Bound(PyFunction method, Value self) : IPyNativeCallable
    {
        public object? Invoke(object?[] args, string[] names, object?[] values) =>
            method.Invoke([self, ..args], names, values);
    }

    // Only a missing own class entry can inherit the canonical root data descriptor.
    private bool InheritsIntegerData(string key) =>
        PyPrimitiveNumberMembers.HasIntegerData(key) && !methods.ContainsKey(key);

    public override string TypeName => "type";
    public override string PythonRepr() => module is string mod
        ? $"<class '{mod}.{name}'>" : $"<class '{name}'>";
    public override object GetAttr(string key) => key switch
    {
        _ when phase != Phase.Ready => throw Reject(),
        "__module__" when module is not null => module,
        "__doc__" => (object?)doc ?? PyNone.Instance,
        "__qualname__" => name,
        _ when methods.TryGetValue(key, out var method) => method,
        _ when InheritsIntegerData(key) => PyPrimitiveNumberMembers.TypeAttribute(Root, key),
        "from_bytes" => PyOps.BindIntFromBytes(this),
        "__name__" => name, "__class__" => PyType.Get("type"),
        "__base__" => Root, "__bases__" => bases, "__mro__" => mro,
        "__new__" or "__hash__" or "__int__" or "__index__" => Unbound(key),
        _ => throw new PyNotImplementedError("int subclass does not expose " + key),
    };

    public object? Invoke(object?[] args, string[] names, object?[] values)
    {
        Require(Phase.Ready);
        // type.__call__ 向真实静态 __new__ 传入类一次；其返回值可能不是本类实例。
        // 此布局仍拒绝自定义 __init__，不合成初始化，也不对返回值再次做整数转换。
        return allocator is not null
            ? allocator.Invoke([this, ..args], names, values)
            : Value.Convert(this, args, names, values);
    }

    // 不把实例包装成普通 PyInstance，也不保存可重用的装箱引用。
    internal sealed class Value : PyNativeObject
    {
        internal readonly PyIntSubclass Layout;
        internal readonly BigInteger Bits;

        private Value(PyIntSubclass cls, BigInteger number)
        {
            Layout = cls;
            Bits = number;
        }

        internal static Value Convert(PyIntSubclass cls, object?[] args, string[] names, object?[] values)
        {
            ArgumentNullException.ThrowIfNull(cls);
            cls.Require(Phase.Ready);
            object raw = PyIntConstructor.Invoke(args, names, values);
            return new Value(cls, PyInt.ToBigInteger(raw));
        }

        // This receipt is local to the four canonical data descriptors; no other numeric lane changes.
        internal object ExactForIntegerData()
        {
            Layout.Require(Phase.Ready);
            return Exact();
        }

        // 每次剥离子类时重新装箱，只有 CP 的小整数缓存区间可以复用身份。
        internal object Exact()
        {
            if (Bits >= long.MinValue && Bits <= long.MaxValue) return PyInt.Box((long)Bits);
            return Bits;
        }

        public override string TypeName => Layout.name;
        public override string PythonRepr() => PyRepr.Repr(Exact());
        // 整数值不可变，附加字段可变；隐式协议决不经实例字典解析。
        private PyDict? fields;
        public override object? GetAttr(string key)
        {
            if (key == "__class__") return Layout;
            if (key == "__dict__") return fields ??= new PyDict();
            if (Layout.InheritsIntegerData(key))
                return PyPrimitiveNumberMembers.ReadIntegerData(this, key);
            if (fields is not null && fields.TryGet(key, out var cached)) return cached;
            if (Layout.methods.TryGetValue(key, out var method))
                return key == "__new__" ? method : new Bound(method, this);
            if (key == "__new__") return Unbound(key);
            if (key == "from_bytes") return PyOps.BindIntFromBytes(Layout);
            if (key is "__hash__" or "__int__" or "__index__") return new Slot(key, this);
            if (key is "__module__" or "__doc__") return Layout.GetAttr(key);
            if (key.StartsWith("__", StringComparison.Ordinal))
                throw new PyNotImplementedError("unsupported int subclass member " + key);
            throw Missing(key);
        }

        public override void SetAttr(string key, object? value)
        {
            if (key == "__class__") throw new PyNotImplementedError("int subclass reassignment");
            if (key == "__dict__")
            {
                fields = value as PyDict ?? throw new PyTypeError($"__dict__ must be set to a dictionary, not a '{PyRepr.TypeName(value)}'");
                return;
            }
            if (Layout.InheritsIntegerData(key))
                throw PyPrimitiveNumberMembers.RejectIntegerDataWrite(this, key);
            (fields ??= new PyDict()).Set(key, value);
        }

        public override void DelAttr(string key)
        {
            if (key == "__class__") throw new PyNotImplementedError("int subclass reassignment");
            if (key == "__dict__") { fields = null; return; }
            if (Layout.InheritsIntegerData(key))
                throw PyPrimitiveNumberMembers.RejectIntegerDataWrite(this, key);
            if (fields is null || ReferenceEquals(fields.Pop(key, true, PyUnbound.Instance), PyUnbound.Instance))
                throw Missing(key);
        }

        internal bool TrySpecial(string key, out object? result)
        {
            result = key is "__hash__" or "__int__" or "__index__" ? new Slot(key, this)
                : key == "__new__" ? Layout.GetAttr(key)
                : Layout.methods.TryGetValue(key, out var method) ? new Bound(method, this) : null;
            return result is not null;
        }
    }

    // 只对两边都已知无重载的数值操作拆箱，避免改变反射运算和用户回调所见身份。
    internal static void NormalizePair(ref object a, ref object b)
    {
        if (a is not Value && b is not Value) return;
        if ((!PyInt.IsInt(a) && a is not (Value or double or PyComplex))
            || (!PyInt.IsInt(b) && b is not (Value or double or PyComplex))) return;
        if (a is Value left) a = left.Exact();
        if (b is Value right) b = right.Exact();
    }

    private static object Exact(object value) => value switch
    {
        Value v => v.Exact(), bool b => PyInt.Box(b ? 1 : 0),
        int or long or BigInteger => value,
        _ => throw new PyTypeError("not an integer"),
    };

    private static readonly Slot Int = new("__int__", null);
    private static readonly Slot Index = new("__index__", null);
    private static readonly Slot Hash = new("__hash__", null);
    private static readonly Slot Allocate = new("__new__", null);
    internal static object Unbound(string key) => key switch
    {
        "__int__" => Int, "__index__" => Index, "__hash__" => Hash, "__new__" => Allocate,
        _ => throw new PyNotImplementedError("unverified integer slot"),
    };

    private sealed class Slot(string key, Value? receiver) : IPyNativeCallable
    {
        public object Invoke(object?[] args, string[] names, object?[] values)
        {
            try
            {
                if (key == "__new__") return New(args, names, values);
                if (receiver is null && args.Length == 0)
                    throw new PyTypeError($"descriptor '{key}' of 'int' object needs an argument");
                object? self = receiver ?? args[0];
                if (self is not Value && !PyInt.IsInt(self))
                    throw new PyTypeError($"descriptor '{key}' requires a 'int' object but received a '{PyRepr.TypeName(self)}'");
                if (names.Length != 0) throw new PyTypeError($"wrapper {key}() takes no keyword arguments");
                int count = args.Length - (receiver is null ? 1 : 0);
                if (count != 0) throw new PyTypeError($"expected 0 arguments, got {count}");
                var raw = Exact(self!);
                return key == "__hash__" ? PyInt.Box(PyHash.Of(raw)) : raw;
            }
            catch (PyBaseException e) { throw (PyBaseException)PyErrors.PrepareRaise(e); }
        }

        private static object New(object?[] args, string[] names, object?[] values)
        {
            if (args.Length == 0) throw new PyTypeError("int.__new__(): not enough arguments");
            var target = args[0];
            // 显式根分配器只创建指定布局，不得回调该类的 __new__（会递归或重放副作用）。
            if (target is PyIntSubclass cls) return Value.Convert(cls, args[1..], names, values);
            if (ReferenceEquals(target, Root)) return PyIntConstructor.Invoke(args[1..], names, values);
            if (ReferenceEquals(target, PyType.Get("bool")))
                throw new PyTypeError("int.__new__(bool) is not safe, use bool.__new__()");
            string? n = target switch { PyClass c => c.Name, PyType t => t.Name, PyNativeType a => a.Name, _ => null };
            if (n is not null) throw new PyTypeError($"int.__new__({n}): {n} is not a subtype of int");
            throw new PyTypeError($"int.__new__(X): X is not a type object ({PyRepr.TypeName(target)})");
        }
    }
}
#endif

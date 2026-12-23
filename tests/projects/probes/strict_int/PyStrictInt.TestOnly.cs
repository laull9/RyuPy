// 受限整数布局的隔离原型：无普通基类准入、无全局类型登记、无可调默认版本。
#if STRICT_INT_PROBE
using System;
using System.Numerics;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>只在整数试验构建可见；不借用普通运行时基类权限。</summary>
    public static object PrepareStrictIntClass(string name, object?[] bases) =>
        PyStrictInt.Begin(name, bases);
}

internal sealed class PyStrictInt : PyNativeObject, IPyNativeCallable
{
    private static PyType Root => PyType.Get("int");
    private readonly string name;
    private readonly PyTuple bases;
    private readonly PyTuple mro;

    private PyStrictInt(string name)
    {
        this.name = name;
        bases = new([Root]);
        mro = new([this, Root, PyBaseObject.Type]);
    }

    private enum Phase { Pending, Finalized, Ready, Failed }
    private Phase phase;
    private string? doc;
    private object? module;
    private PyFunction? reduce;

    internal static PyStrictInt Define(string name, object? parent)
    {
        var cls = Begin(name, [parent]);
        cls.Finish();
        cls.Publish();
        return cls;
    }

    internal static PyStrictInt Begin(string name, object?[] bases)
    {
        if (bases is not [var parent] || !ReferenceEquals(parent, Root))
            throw new PyNotImplementedError("probe requires the canonical int root");
        var cls = new PyStrictInt(name);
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

    internal void Finish() { Require(Phase.Pending); phase = Phase.Finalized; }
    internal void Publish() { Require(Phase.Finalized); phase = Phase.Ready; }
    internal bool Contains(string key)
    {
        Require(Phase.Pending);
        return key switch
        {
            "__module__" => module is not null,
            "__qualname__" => true,
            "__doc__" => doc is not null,
            "__reduce__" => reduce is not null,
            _ => false,
        };
    }

    public override void SetAttr(string key, object? value)
    {
        Require(Phase.Pending);
        if (key == "__doc__" && value is string text && doc is null && reduce is null)
            doc = text;
        else if (key == "__reduce__" && reduce is null &&
            value is PyFunction { Name: "__reduce__", UsesSuper: false, Env: null } method &&
            method.Signature.Kinds is [PyParamKind.PositionalOrKeyword, PyParamKind.PositionalOrKeyword, PyParamKind.PositionalOrKeyword] &&
            method.Signature.HasDefault is [false, true, true] &&
            method.Defaults is [_, var factory, PyTuple { Length: 0 }] &&
            ReferenceEquals(factory, PyType.Get("NoneType")))
            reduce = method;
        else throw Reject();
    }

    // 绑定真实编译函数，保留定义时求值的默认参数和调用时覆盖；不合成返回值。
    private sealed class Bound(PyFunction method, Value self) : IPyNativeCallable
    {
        public object? Invoke(object?[] args, string[] names, object?[] values) =>
            method.Invoke([self, ..args], names, values);
    }

    public override string TypeName => "type";
    public override object GetAttr(string key) => key switch
    {
        _ when phase != Phase.Ready => throw Reject(),
        "__module__" when module is not null => module,
        "__doc__" => (object?)doc ?? PyNone.Instance,
        "__qualname__" => name,
        "__reduce__" when reduce is not null => reduce,
        "__name__" => name, "__class__" => PyType.Get("type"),
        "__base__" => Root, "__bases__" => bases, "__mro__" => mro,
        "__new__" or "__hash__" or "__int__" or "__index__" => Unbound(key),
        _ => throw new PyNotImplementedError("probe does not expose " + key),
    };

    public object Invoke(object?[] args, string[] names, object?[] values) =>
        Value.Convert(this, args, names, values);

    // 不把实例包装成普通 PyInstance，也不保存可重用的装箱引用。
    internal sealed class Value : PyNativeObject
    {
        internal readonly PyStrictInt Layout;
        internal readonly BigInteger Bits;

        private Value(PyStrictInt cls, BigInteger number)
        {
            Layout = cls;
            Bits = number;
        }

        internal static Value Convert(PyStrictInt cls, object?[] args, string[] names, object?[] values)
        {
            ArgumentNullException.ThrowIfNull(cls);
            cls.Require(Phase.Ready);
            object raw = PyIntConstructor.Invoke(args, names, values);
            return new Value(cls, PyInt.ToBigInteger(raw));
        }

        // 每次剥离子类时重新装箱，只有 CP 的小整数缓存区间可以复用身份。
        internal object Exact()
        {
            if (Bits >= long.MinValue && Bits <= long.MaxValue) return PyInt.Box((long)Bits);
            return Bits;
        }

        public override string TypeName => Layout.name;
        public override string PythonRepr() => PyRepr.Repr(Exact());
        public override object GetAttr(string key) => key switch
        {
            "__class__" => Layout,
            "__reduce__" when Layout.reduce is { } method => new Bound(method, this),
            "__hash__" or "__int__" or "__index__" => new Slot(key, this),
            _ => throw new PyNotImplementedError("unsupported instance member " + key),
        };
    }

    // 版本仅由隔离对照注入。生产未导出 operator.index，也不允许用运行时开关修改其语义。
    internal static object OperatorIndex(object value, string version)
    {
        if (value is not Value && !PyInt.IsInt(value))
            throw new PyNotImplementedError("non-integral operand");
        return version switch
        {
            "3.9.25" => value,
            "3.12.13" => Exact(value),
            _ => throw new PyNotImplementedError("unknown CPython index contract"),
        };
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
            if (target is PyStrictInt cls) return cls.Invoke(args[1..], names, values);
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

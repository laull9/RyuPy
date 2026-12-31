// 真实int/bool/float有限数值成员。仅实际内建接收者使用，独立于数值运算快路和ABC/转换协议。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyPrimitiveNumberMembers
{
    private static bool IsName(string name) =>
        name is "real" or "imag" or "numerator" or "denominator" or "conjugate" or "as_integer_ratio";

    private static bool IsProperty(string name) => name is "real" or "imag" or "numerator" or "denominator";
    private static bool IsRationalName(string name) => name is "numerator" or "denominator";
    internal static bool HasInstance(object? value, string name) => IsName(name)
        && (PyInt.IsInt(value) || value is double && !IsRationalName(name));
    internal static bool HasMethod(object? value, string name) => (name is "conjugate" or "as_integer_ratio")
        && (PyInt.IsInt(value) || value is double);

    // 仅根type的真实驻留引用；bool继承同一int描述符，不另造同名对象。
    internal static bool HasType(PyType owner, string name) => name == "__repr__"
        ? ReferenceEquals(owner, Roots.Int) || ReferenceEquals(owner, Roots.Float)
        : IsName(name) && (ReferenceEquals(owner, Roots.Int) || ReferenceEquals(owner, Roots.Bool)
            || ReferenceEquals(owner, Roots.Float) && !IsRationalName(name));
    internal static bool HasMember(object? value, string name) =>
        HasInstance(value, name) || value is PyType owner && HasType(owner, name);

    private static class Roots
    {
        internal static readonly PyType Int = PyType.Get("int");
        internal static readonly PyType Bool = PyType.Get("bool");
        internal static readonly PyType Float = PyType.Get("float");
        internal static readonly Dictionary<string, Descriptor> Integer = new(StringComparer.Ordinal)
        {
            ["real"] = new Data(Int, "real"),
            ["imag"] = new Data(Int, "imag"),
            ["numerator"] = new Data(Int, "numerator"),
            ["denominator"] = new Data(Int, "denominator"),
            ["conjugate"] = new Method(Int, "conjugate"),
            ["as_integer_ratio"] = new Method(Int, "as_integer_ratio"),
        };
        internal static readonly Dictionary<string, Descriptor> Floating = new(StringComparer.Ordinal)
        {
            ["real"] = new Data(Float, "real"),
            ["imag"] = new Data(Float, "imag"),
            ["conjugate"] = new Method(Float, "conjugate"),
            ["as_integer_ratio"] = new Method(Float, "as_integer_ratio"),
        };
    }

#if NATIVE_INT_SUBCLASS
    // The explicitly created local integer layout uses only these existing data descriptors.
    internal static bool HasIntegerData(string name) => IsProperty(name)
        && Roots.Integer.TryGetValue(name, out var descriptor) && descriptor is Data;

    internal static object ReadIntegerData(PyIntSubclass.Value receiver, string name) =>
        LocalIntegerData(name).ReadLocalSubclass(receiver);

    internal static PyAttributeError RejectIntegerDataWrite(PyIntSubclass.Value receiver, string name) =>
        LocalIntegerData(name).RejectLocalSubclassMutation(receiver);

    private static Data LocalIntegerData(string name) =>
        Roots.Integer.TryGetValue(name, out var descriptor) && descriptor is Data data
            ? data : throw new InvalidOperationException("invalid integer data descriptor");
#endif

    // Explicit root repr slots are distinct from the ordinary instance numeric member table.
    private static class ReprRoots
    {
        internal static readonly ReprSlot Integer = new(Roots.Int);
        internal static readonly ReprSlot Floating = new(Roots.Float);
    }

    internal static object TypeAttribute(PyType owner, string name) => name == "__repr__"
        ? ReferenceEquals(owner, Roots.Int) ? ReprRoots.Integer
            : ReferenceEquals(owner, Roots.Float) ? ReprRoots.Floating
            : throw new InvalidOperationException("invalid primitive repr root")
        : (ReferenceEquals(owner, Roots.Float) ? Roots.Floating : Roots.Integer)[name];

    internal static object InstanceAttribute(object receiver, string name) =>
        IsProperty(name) ? Read(receiver, name) : Bind(receiver, name);

    private static object IntegerSelf(object receiver) => receiver is bool flag ? PyOps.BoxInt(flag ? 1 : 0) : receiver;

    private static object Read(object receiver, string name) =>
        receiver is double ? (name == "real" ? receiver : 0.0)
        : name switch
        {
            "real" or "numerator" => IntegerSelf(receiver),
            "imag" => PyOps.BoxInt(0),
            "denominator" => PyOps.BoxInt(1),
            _ => throw new InvalidOperationException("invalid primitive numeric property"),
        };

    private static PyBuiltinMethod Bind(object receiver, string name) =>
        new(receiver, name, static (self, member, args, names, _) => InvokeBound(self, member, args.Length, names.Length));

    internal static object InvokeBound(object receiver, string name, int count, int keywords) =>
        Invoke(receiver, name, receiver is double ? "float" : "int", count, keywords); // CPython 3.12 使用声明根；3.9 bool错误文案不同。

    private static object Invoke(object receiver, string name, string owner, int count, int keywords)
    {
        if (keywords != 0) throw Error(new PyTypeError($"{owner}.{name}() takes no keyword arguments"));
        if (count != 0) throw Error(new PyTypeError($"{owner}.{name}() takes no arguments ({count} given)"));
        if (name == "conjugate") return IntegerSelf(receiver);
        return receiver is double number ? FloatRatio(number) : new PyTuple([IntegerSelf(receiver), PyOps.BoxInt(1)]);
    }

    private static object SmallOrWide(BigInteger n) =>
        n >= long.MinValue && n <= long.MaxValue ? PyOps.BoxInt((long)n) : n;

    // 同一IEEE解码已用于精确混合比较和hash；这里只为显式ratio物化有限的二次幂整数。
    // 先去掉公共2因子，分母为正；零/次正规/最大有限值无需浮点舍入。
    private static PyTuple FloatRatio(double number)
    {
        if (double.IsInfinity(number)) throw Error(new PyOverflowError("cannot convert Infinity to integer ratio"));
        if (double.IsNaN(number)) throw Error(new PyValueError("cannot convert NaN to integer ratio"));
        PyFiniteNumericHash.Decompose(number, out BigInteger numerator, out int exponent, out bool negative);
        if (numerator.IsZero) return new PyTuple([PyOps.BoxInt(0), PyOps.BoxInt(1)]);
        while (exponent < 0 && numerator.IsEven)
        {
            numerator >>= 1;
            exponent++;
        }
        if (negative) numerator = -numerator;
        if (exponent >= 0) return new PyTuple([SmallOrWide(numerator << exponent), PyOps.BoxInt(1)]);
        return new PyTuple([SmallOrWide(numerator), SmallOrWide(BigInteger.One << -exponent)]);
    }

    internal static PyBaseException MutationError(object receiver, string name)
    {
        if (receiver is PyType type)
            return Error(new PyTypeError($"cannot set '{name}' attribute of immutable type '{type.Name}'"));
        if (IsProperty(name))
            return ReadOnly(receiver is double ? Roots.Float : Roots.Int, name);
        return Error(new PyAttributeError($"'{PyRepr.TypeName(receiver)}' object attribute '{name}' is read-only"));
    }

    private static PyAttributeError ReadOnly(PyType owner, string name) =>
        Error(new PyAttributeError($"attribute '{name}' of '{owner.Name}' objects is not writable"));

    private static T Error<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);

    // 一个真实所属根的descriptor固定身份；未知代理或未验数值布局不使用转换槽/短名称猜接收者。
    internal abstract class Descriptor(PyType owner, string name) : PyNativeObject
    {
        protected PyType Owner => owner;
        protected string Name => name;
        internal PyType TypeIdentity => PyType.Get(TypeName);

        protected object RequireReceiver(object? receiver, bool wrapperCall = false)
        {
            if (ReferenceEquals(owner, Roots.Int) ? PyInt.IsInt(receiver) : receiver is double) return receiver!;
#if NATIVE_INT_SUBCLASS
            if (ReferenceEquals(owner, Roots.Int) && receiver is PyIntSubclass.Value integer)
            {
                if (this is Data) return integer.ExactForIntegerData();
                throw Error(new PyNotImplementedError("numeric primitive descriptor on int subclass layout is not supported"));
            }
#endif
            if (receiver is IPyForeignObject or PyInstance { ForeignInstance: not null }
                || receiver is PyBaseException { ForeignObject: not null }
                || ReferenceEquals(owner, Roots.Int) && receiver is PyInspectKind)
                throw Error(new PyNotImplementedError("numeric primitive descriptor requires a verified local receiver"));
            throw Error(new PyTypeError(wrapperCall
                ? $"descriptor '{name}' requires a '{owner.Name}' object but received a '{PyRepr.TypeName(receiver)}'"
                : $"descriptor '{name}' for '{owner.Name}' objects doesn't apply to a '{PyRepr.TypeName(receiver)}' object"));
        }

        protected abstract object Access(object receiver);

        public override object? GetAttr(string attribute) => attribute switch
        {
            "__name__" => name, "__qualname__" => owner.Name + "." + name,
            "__objclass__" => owner, "__class__" => TypeIdentity,
            "__get__" => new Protocol(this, attribute),
            "__set__" or "__delete__" when this is Data => new Protocol(this, attribute),
            _ => throw Missing(attribute),
        };

        internal object InvokeProtocol(string member, object?[] args, string[] names)
        {
            if (names.Length != 0) throw Error(new PyTypeError($"{member}() takes no keyword arguments"));
            if (member == "__get__")
            {
                if (args.Length is not (1 or 2))
                    throw Error(new PyTypeError($"expected 1 or 2 arguments, got {args.Length}"));
                if (args[0] is null or PyNone)
                {
                    if (args.Length == 1 || args[1] is null or PyNone)
                        throw Error(new PyTypeError("__get__(None, None) is invalid"));
                    return this;
                }
                return Access(RequireReceiver(args[0]));
            }
            int count = member == "__set__" ? 2 : 1;
            if (args.Length != count)
                throw Error(new PyTypeError($"expected {count} arguments, got {args.Length}"));
            RequireReceiver(args[0]);
            throw ReadOnly(owner, name);
        }
    }

    private sealed class Data(PyType owner, string name) : Descriptor(owner, name)
    {
        public override string TypeName => "getset_descriptor";
        public override string PythonRepr() => $"<attribute '{Name}' of '{Owner.Name}' objects>";
        protected override object Access(object receiver) => Read(receiver, Name);
#if NATIVE_INT_SUBCLASS
        internal object ReadLocalSubclass(PyIntSubclass.Value receiver) => Access(RequireReceiver(receiver));
        internal PyAttributeError RejectLocalSubclassMutation(PyIntSubclass.Value receiver)
        {
            _ = RequireReceiver(receiver);
            return ReadOnly(Owner, Name);
        }
#endif
    }

    private sealed class Method(PyType owner, string name) : Descriptor(owner, name), IPyNativeCallable
    {
        public override string TypeName => "method_descriptor";
        public override string PythonRepr() => $"<method '{Name}' of '{Owner.Name}' objects>";
        protected override object Access(object receiver) => Bind(receiver, Name);
        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            if (args.Length == 0) throw Error(new PyTypeError($"unbound method {Owner.Name}.{Name}() needs an argument"));
            return PyPrimitiveNumberMembers.Invoke(RequireReceiver(args[0]), Name, Owner.Name, args.Length - 1, names.Length);
        }
    }

    // Only the canonical explicit int/float root slot: no instance dispatch or user conversion.
    private sealed class ReprSlot(PyType owner) : Descriptor(owner, "__repr__"), IPyNativeCallable
    {
        public override string TypeName => "wrapper_descriptor";
        public override string PythonRepr() => $"<slot wrapper '__repr__' of '{Owner.Name}' objects>";
        protected override object Access(object receiver) => new BoundRepr(this, receiver);

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            if (args.Length == 0)
                throw Error(new PyTypeError($"descriptor '__repr__' of '{Owner.Name}' object needs an argument"));
            return InvokeRepr(RequireReceiver(args[0], wrapperCall: true), args.Length - 1, names.Length);
        }
    }

    private sealed class BoundRepr(ReprSlot descriptor, object receiver) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "method-wrapper";
        public override object? GetAttr(string name) => name switch
        {
            "__self__" => receiver,
            "__name__" or "__qualname__" or "__objclass__" => descriptor.GetAttr(name),
            "__class__" => PyType.Get(TypeName),
            _ => throw Missing(name),
        };
        public object? Invoke(object?[] args, string[] names, object?[] values) =>
            InvokeRepr(receiver, args.Length, names.Length);
    }

    private static string InvokeRepr(object receiver, int count, int keywords)
    {
        if (keywords != 0) throw Error(new PyTypeError("wrapper __repr__() takes no keyword arguments"));
        if (count != 0) throw Error(new PyTypeError($"expected 0 arguments, got {count}"));
        return receiver switch
        {
            bool flag => flag ? "1" : "0",
            long number => number.ToString(CultureInfo.InvariantCulture),
            int number => number.ToString(CultureInfo.InvariantCulture),
            BigInteger number => (number.Sign < 0 ? "-" : "") + PyBuiltinFormat.DecimalDigits(BigInteger.Abs(number)),
            double number => PyFormat.FloatRepr(number),
            _ => throw new InvalidOperationException("invalid primitive repr receiver"),
        };
    }

    internal sealed class Protocol(Descriptor descriptor, string member) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "method-wrapper";
        public override object? GetAttr(string name) => name switch
        {
            "__self__" => descriptor, "__name__" => member,
            "__qualname__" => descriptor.TypeName + "." + member,
            "__objclass__" => descriptor.TypeIdentity, "__class__" => PyType.Get(TypeName),
            _ => throw Missing(name),
        };
        public object? Invoke(object?[] args, string[] names, object?[] values) => descriptor.InvokeProtocol(member, args, names);
    }
}

using System;
using System.Numerics;

namespace RyuPy.Runtime;

// divmod 是独立二元协议，不允许拆成 // 和 %：既会重复副作用，也会丢掉商余关联。
internal static class PyDivmodBuiltin
{
    internal static object? Invoke(object?[] args, string[] names)
    {
        if (names.Length != 0) throw Own(new PyTypeError("divmod() takes no keyword arguments"));
        if (args.Length != 2) throw Own(new PyTypeError($"divmod expected 2 arguments, got {args.Length}"));
        object? a = args[0], b = args[1];
        if (PyInt.IsInt(a) && PyInt.IsInt(b))
        {
            BigInteger divisor = PyInt.ToBigInteger(b!);
            if (divisor.IsZero) throw Own(new PyZeroDivisionError("integer division or modulo by zero"));
            var (q, r) = PyInt.FloorDivRem(PyInt.ToBigInteger(a!), divisor);
            return new PyTuple([PyInt.Normalize(q), PyInt.Normalize(r)]);
        }
        if ((a is double || PyInt.IsInt(a)) && (b is double || PyInt.IsInt(b)))
            return Floating(AsFloat(a!), AsFloat(b!));
        return Dispatch(a, b);
    }

    // BigInteger 显式转换可能直接截尾；混合运算要求先舍入至最近偶数。
    internal static double AsFloat(object value)
    {
        if (value is not BigInteger n) return PyOps.ToDouble(value);
        BigInteger magnitude = BigInteger.Abs(n);
        long bits = magnitude.GetBitLength();
        if (bits > 1024) throw Own(new PyOverflowError("int too large to convert to float"));
        if (bits <= 53) return (double)n;
        int shift = (int)bits - 53;
        BigInteger top = magnitude >> shift;
        BigInteger remainder = magnitude - (top << shift), half = BigInteger.One << (shift - 1);
        if (remainder > half || (remainder == half && !top.IsEven)) top++;
        double result = Math.ScaleB((double)top, shift);
        if (double.IsInfinity(result)) throw Own(new PyOverflowError("int too large to convert to float"));
        return n.Sign < 0 ? -result : result;
    }

    // 由截断余数反推接近整数的商，修正异号和最后一位浮点误差（例如 1.0/0.1）。
    private static PyTuple Floating(double a, double b)
    {
        if (b == 0) throw Own(new PyZeroDivisionError("float divmod()"));
        double r = a % b, q = (a - r) / b;
        if (r == 0) r = Math.CopySign(0.0, b);
        else if ((r < 0) != (b < 0)) { r += b; q -= 1.0; }
        double floor = q == 0 ? Math.CopySign(0.0, a / b) : Math.Floor(q);
        if (q - floor > 0.5) floor += 1.0;
        return new PyTuple([floor, r]);
    }

    private static PyClass? ClassOf(object? value) => value switch
    {
        IPyForeignObject or PyInstance { ForeignInstance: not null } or PyNativeObject or PyNamedTupleInstance =>
            throw Own(new PyNotImplementedError("foreign or native divmod slots are not supported")),
        PyInstance instance => instance.Class,
        PyBaseException error => error.PythonClass,
        _ => null,
    };

    private static object? Slot(PyClass? cls, string name)
    {
        if (cls is null || !cls.TryLookup(name, out _, out object? raw)) return PyUnbound.Instance;
        if (raw is not (PyFunction or PyStaticMethod or PyClassMethod or PyNone))
            throw Own(new PyNotImplementedError("custom divmod descriptors are not supported"));
        return raw;
    }

    private static bool TrySlot(object? self, PyClass? cls, string name, object? other, out object? result)
    {
        result = null;
        return Slot(cls, name) is not PyUnbound && PyObject.TryMethod1(self, name, other, out result)
            && result is not PyNotImplemented;
    }

    private static object? Dispatch(object? a, object? b)
    {
        PyClass? left = ClassOf(a), right = ClassOf(b);
        bool same = left is not null && ReferenceEquals(left, right);
        bool rightFirst = !same && left is not null && right is not null && right.IsSubclassOf(left)
            && !ReferenceEquals(Slot(right, "__rdivmod__"), Slot(left, "__rdivmod__"));
        if (rightFirst && TrySlot(b, right, "__rdivmod__", a, out var reflected)) return reflected;
        if (TrySlot(a, left, "__divmod__", b, out var forward)) return forward;
        if (!same && !rightFirst && TrySlot(b, right, "__rdivmod__", a, out var reverse)) return reverse;
        throw Own(new PyTypeError($"unsupported operand type(s) for divmod(): '{PyRepr.TypeName(a)}' and '{PyRepr.TypeName(b)}'"));
    }

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);
}

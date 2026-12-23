// 仅既有显式被动整数派生布局。用已有 native 特殊协议分派；精确数值直接走其原有实现。
#if NATIVE_INT_SUBCLASS
namespace RyuPy.Runtime;

internal sealed partial class PyIntSubclass
{
    private static bool IsRealScalar(object? value) => PyInt.IsInt(value) || value is Value or double;
    private static object ExactScalar(object value) => value is Value number ? number.Exact() : value;

    // 字典序的原 Order fallback，已排除所有普通 scalar 与文本快路径。
    internal static bool TryOrderPayload(ref object a, ref object b)
    {
        if (a is not Value && b is not Value) return false;
        if (!IsRealScalar(a) || !IsRealScalar(b)) return false;
        a = ExactScalar(a); b = ExactScalar(b);
        return true;
    }

    internal sealed partial class Value
    {
        // 只有内部槽调用，不冒充已实现 int.__add__ 等全部反射描述符。
        // 既有 HIR 与布局守卫禁止数值槽重写，因而这里可以复用原 exact 本机运算。
        internal bool TryNumericSlot(string name, object?[] args, out object? result)
        {
            result = null;
            if (args.Length == 0)
            {
                switch (name)
                {
                    case "__bool__": result = PyOps.BoxBool(!Bits.IsZero); return true;
                    case "__hash__": result = PyInt.Box(PyHash.Of(Exact())); return true;
                    case "__pos__": result = Exact(); return true;
                    case "__neg__": result = PyOps.Unary(PyOps.Neg, Exact()); return true;
                    case "__invert__": result = PyOps.Unary(PyOps.Invert, Exact()); return true;
                }
            }
            if (args.Length != 1) return false;
            int cmp = name switch
            {
                "__eq__" => PyOps.Eq, "__ne__" => PyOps.Ne,
                "__lt__" => PyOps.Lt, "__le__" => PyOps.Le,
                "__gt__" => PyOps.Gt, "__ge__" => PyOps.Ge,
                _ => 0,
            };
            if (cmp != 0)
            {
                // 混合 complex 只支持等/不等；未知对象保留另一侧真实富比较回调。
                if (!IsRealScalar(args[0]) && !(cmp is PyOps.Eq or PyOps.Ne && args[0] is PyComplex))
                    { result = PyNotImplemented.Instance; return true; }
                result = PyOps.BoxBool(PyOps.Compare(cmp, Exact(), ExactScalar(args[0]!)));
                return true;
            }
            int binary = name switch
            {
                "__add__" or "__radd__" => PyOps.Add,
                "__sub__" or "__rsub__" => PyOps.Sub,
                "__mul__" or "__rmul__" => PyOps.Mul,
                "__truediv__" or "__rtruediv__" => PyOps.TrueDiv,
                "__floordiv__" or "__rfloordiv__" => PyOps.FloorDiv,
                "__mod__" or "__rmod__" => PyOps.Mod,
                "__pow__" or "__rpow__" => PyOps.Pow,
                "__and__" or "__rand__" => PyOps.BitAnd,
                "__or__" or "__ror__" => PyOps.BitOr,
                "__xor__" or "__rxor__" => PyOps.BitXor,
                "__lshift__" or "__rlshift__" => PyOps.LShift,
                "__rshift__" or "__rrshift__" => PyOps.RShift,
                _ => 0,
            };
            if (binary == 0) return false;
            object? other = args[0];
            bool arithmetic = binary is PyOps.Add or PyOps.Sub or PyOps.Mul or PyOps.TrueDiv or PyOps.Pow;
            bool real = arithmetic || binary is PyOps.Mod or PyOps.FloorDiv;
            if (!PyInt.IsInt(other) && other is not Value &&
                !(real && other is double) && !(arithmetic && other is PyComplex))
            { result = PyNotImplemented.Instance; return true; }
            object self = Exact();
            object operand = ExactScalar(other!);
            // __rshift__ 是正移位而非反射；__rrshift__ 才是反射，需判完整协议。
            bool reversed = name is "__radd__" or "__rsub__" or "__rmul__" or "__rtruediv__" or "__rfloordiv__"
                or "__rmod__" or "__rpow__" or "__rand__" or "__ror__" or "__rxor__" or "__rlshift__" or "__rrshift__";
            result = reversed ? PyOps.Binary(binary, operand, self) : PyOps.Binary(binary, self, operand);
            return true;
        }
    }
}
#endif

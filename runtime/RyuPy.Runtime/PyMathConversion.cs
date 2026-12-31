// math 的实数协议不同于 float()：不接受字符串，并严格验证 __float__/__index__ 的结果类型。
using System;
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyMathConversion
{
    internal static double Real(object? value)
    {
        if (value is IPyForeignObject foreign) return (double)foreign.ReadScalar("float");
        if (value is PyInstance { ForeignInstance: { } foreignDerived }) return (double)foreignDerived.ReadScalar("float");
        if (value is double || PyInt.IsInt(value)) return PyOps.ToDouble(value!);
        if (PyObject.TryMethod(value, "__float__", [], out object? floating))
        {
            if (floating is double number) return number;
            string resultName = PyRepr.TypeName(floating);
            // CPython 的诊断使用真实接收者类型，而不是方法定义者或可替换的 Python 属性。
            // 只对已有普通本机对象与已确认的 ASCII 名称采用 50-byte 精度；其余保留原诊断。
            if (PyProvider.Current is null && IsOrdinaryDiagnosticInstance(value)
                && IsPlainDiagnosticResult(floating) && value is PyInstance instance
                && IsAsciiName(instance.Class.Name) && IsAsciiName(resultName))
                throw new PyTypeError($"{DiagnosticName(instance.Class.Name)}.__float__ returned non-float (type {DiagnosticName(resultName)})");
            throw new PyTypeError($"__float__ returned non-float (type {resultName})");
        }
        if (PyObject.TryMethod(value, "__index__", [], out object? indexed))
        {
            if (PyInt.IsInt(indexed)) return PyOps.ToDouble(indexed!);
            throw new PyTypeError($"__index__ returned non-int (type {PyRepr.TypeName(indexed)})");
        }
        throw new PyTypeError($"must be real number, not {PyRepr.TypeName(value)}");
    }

    // 这些是现有普通类/特殊布局的排除事实，仅限定诊断精度，不改变分派或赋予任何能力。
    private static bool IsOrdinaryDiagnosticInstance(object? value) =>
        value is PyInstance instance && value.GetType() == typeof(PyInstance)
        && instance.ForeignInstance is null && instance.Class is { } cls
        && cls.HasOrdinaryHashSlots && cls.ForeignClass is null && !cls.HasForeignHierarchy
        && cls.Template is null && cls.BuiltinBase is null && cls.ExceptionFactory is null
        && !cls.HasMultipleInheritance && !cls.HasSlotLayout && !cls.IsLexicalFactoryFamily
        && !cls.HasStringLayout && !cls.HasListLayout && !cls.HasDictLayout
        && cls.NamedTupleLayout is null && !cls.HasEnumMetadata && !cls.DataclassActive
        && !cls.DataclassSlotsReplacement && !cls.InheritsSlotDataclass
        && !cls.IsNativeRuntimeClass && !cls.IsTypingIoFamily && !cls.IsTypingGenericFamily;

    private static bool IsPlainDiagnosticResult(object? value) =>
        value is null or PyNone or bool or int or long or BigInteger or string
        || IsOrdinaryDiagnosticInstance(value);

    private static bool IsAsciiName(string name)
    {
        if (name.Length == 0) return false;
        foreach (char c in name)
            if (c == '\0' || c > '\x7f') return false;
        return true;
    }

    private static string DiagnosticName(string name) => name.Length <= 50 ? name : name[..50];

    internal static object? Integral(object? value, string operation)
    {
        if (PyInt.IsInt(value)) return PyInt.Normalize(PyInt.ToBigInteger(value!));
        if (value is not double && PyObject.TryMethod(value, "__" + operation + "__", [], out object? result))
            return result;
        if (value is not double && operation == "trunc")
            throw new PyTypeError($"type {PyRepr.TypeName(value)} doesn't define __trunc__ method");
        double number = Real(value);
        double rounded = operation switch { "floor" => Math.Floor(number), "ceil" => Math.Ceiling(number), _ => Math.Truncate(number) };
        return PyInt.Normalize(PyOps.TruncateToInteger(rounded, "float"));
    }

    internal static double Logarithm(object? value, bool decimalBase)
    {
        // 巨大整数求对数不先转换成 double，否则本来有限的答案会在转换时溢出。
        if (value is BigInteger integer)
        {
            if (integer.Sign <= 0) throw new PyValueError("math domain error");
            double converted = (double)integer;
            if (double.IsInfinity(converted)) return decimalBase ? BigInteger.Log10(integer) : BigInteger.Log(integer);
        }
        double number = Real(value);
        if (number <= 0) throw new PyValueError("math domain error");
        return decimalBase ? Math.Log10(number) : Math.Log(number);
    }
}

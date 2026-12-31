// math 首批标量 API：在调用宿主数学函数前后明确处理定义域、无穷和溢出。
// 普通有限输入沿用宿主 libm 精度；跨平台末位误差通过容差验收，不宣称逐位等价。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>math 原生模块的逐 API 实现，不替换编译器内部整数算术 PyMath。</summary>
public static class PyMathModule
{
    private static readonly object NoBase = new();

    /// <summary>构造已实现的公开函数和常量；未列出的 API 不伪造占位实现。</summary>
    public static Dictionary<string, object?> CreateAttributes() => new(StringComparer.Ordinal)
    {
        ["pi"] = Math.PI, ["e"] = Math.E, ["tau"] = 2 * Math.PI,
        ["gcd"] = PyMathExactIntegers.Create(lcm: false),
        ["lcm"] = PyMathExactIntegers.Create(lcm: true),
        ["isqrt"] = PyMathExactIntegers.CreateIsqrt(),
        ["inf"] = double.PositiveInfinity, ["nan"] = double.NaN,
        ["sqrt"] = Unary("sqrt", x => Domain(x, Math.Sqrt, x < 0)),
        ["fabs"] = Unary("fabs", Math.Abs),
        ["exp"] = Unary("exp", x => Range(x, Math.Exp)),
        ["sin"] = Unary("sin", x => Domain(x, Math.Sin, double.IsInfinity(x))),
        ["cos"] = Unary("cos", x => Domain(x, Math.Cos, double.IsInfinity(x))),
        ["tan"] = Unary("tan", x => Domain(x, Math.Tan, double.IsInfinity(x))),
        ["asin"] = Unary("asin", x => Domain(x, Math.Asin, Math.Abs(x) > 1)),
        ["acos"] = Unary("acos", x => Domain(x, Math.Acos, Math.Abs(x) > 1)),
        ["atan"] = Unary("atan", Math.Atan),
        ["atan2"] = Binary("atan2", ["y", "x"], Atan2),
        ["sinh"] = Unary("sinh", x => Range(x, Math.Sinh)),
        ["cosh"] = Unary("cosh", x => Range(x, Math.Cosh)),
        ["tanh"] = Unary("tanh", Math.Tanh),
        ["asinh"] = Unary("asinh", Math.Asinh),
        ["acosh"] = Unary("acosh", x => Domain(x, Math.Acosh, x < 1)),
        ["atanh"] = Unary("atanh", x => Domain(x, Math.Atanh, Math.Abs(x) >= 1)),
        // 角度换算使用预先舍入的比例；有限乘积溢出按浮点规则产出无穷，不抛 range error。
        ["degrees"] = Unary("degrees", x => x * (180.0 / Math.PI)),
        ["radians"] = Unary("radians", x => x * (Math.PI / 180.0)),
        ["copysign"] = Binary("copysign", ["x", "y"], Math.CopySign),
        ["remainder"] = Binary("remainder", ["x", "y"], PyMathResidualNorm.Remainder),
        ["fmod"] = Binary("fmod", ["x", "y"], PyMathResidualNorm.Fmod),
        ["hypot"] = PyMathResidualNorm.CreateHypot(),
        ["isfinite"] = One("isfinite", x => double.IsFinite(PyMathConversion.Real(x))),
        ["isinf"] = One("isinf", x => double.IsInfinity(PyMathConversion.Real(x))),
        ["isnan"] = One("isnan", x => double.IsNaN(PyMathConversion.Real(x))),
        ["floor"] = One("floor", x => PyMathConversion.Integral(x, "floor")),
        ["ceil"] = One("ceil", x => PyMathConversion.Integral(x, "ceil")),
        ["trunc"] = One("trunc", x => PyMathConversion.Integral(x, "trunc")),
        ["log10"] = One("log10", x => PyMathConversion.Logarithm(x, true)),
        ["log"] = PyNativeFunctions.Create("log", ["x", "base"], [null, NoBase], 1,
            a => Log(a[0], a[1]), ["posonly", "posonly"]),
        ["pow"] = PyNativeFunctions.Create("pow", ["x", "y"], [null, null], 2,
            a => Power(PyMathConversion.Real(a[0]), PyMathConversion.Real(a[1])), ["posonly", "posonly"]),
    };

    private static PyFunction One(string name, Func<object?, object?> operation) =>
        PyNativeFunctions.CreateUnary(name, operation);
    private static PyFunction Unary(string name, Func<double, double> operation) =>
        One(name, value => operation(PyMathConversion.Real(value)));
    private static PyFunction Binary(string name, string[] names, Func<double, double, double> operation) =>
        PyNativeFunctions.Create(name, names, [null, null], 2,
            a => operation(PyMathConversion.Real(a[0]), PyMathConversion.Real(a[1])), ["posonly", "posonly"]);

    // IEEE 754 的特殊象限在调用宿主 libm 前确定，包括 x/y 的有符号零。
    private static double Atan2(double y, double x)
    {
        if (double.IsNaN(y) || double.IsNaN(x)) return double.NaN;
        bool negativeX = Math.CopySign(1.0, x) < 0;
        if (double.IsInfinity(y))
        {
            double angle = double.IsInfinity(x)
                ? (negativeX ? 0.75 * Math.PI : 0.25 * Math.PI)
                : 0.5 * Math.PI;
            return Math.CopySign(angle, y);
        }
        if (double.IsInfinity(x) || y == 0)
            return Math.CopySign(negativeX ? Math.PI : 0.0, y);
        return Math.Atan2(y, x);
    }

    private static double Domain(double value, Func<double, double> operation, bool invalid)
    {
        if (invalid) throw new PyValueError("math domain error");
        return operation(value);
    }
    private static double Range(double value, Func<double, double> operation)
    {
        double result = operation(value);
        if (double.IsFinite(value) && double.IsInfinity(result)) throw new PyOverflowError("math range error");
        return result;
    }
    private static double Log(object? value, object? basis)
    {
        double numerator = PyMathConversion.Logarithm(value, false);
        if (ReferenceEquals(basis, NoBase)) return numerator;
        double denominator = PyMathConversion.Logarithm(basis, false);
        if (denominator == 0) throw new PyZeroDivisionError("float division by zero");
        return numerator / denominator;
    }
    private static double Power(double x, double y)
    {
        // 这两条恒等式优先于 NaN 传播，与 CPython 的 math.pow 而非复数 ** 对齐。
        if (y == 0 || x == 1) return 1;
        if (double.IsNaN(x) || double.IsNaN(y)) return double.NaN;
        if (x == 0 && y < 0 && double.IsFinite(y)) throw new PyValueError("math domain error");
        if (x < 0 && double.IsFinite(x) && double.IsFinite(y) && y != Math.Truncate(y))
            throw new PyValueError("math domain error");
        double result = Math.Pow(x, y);
        if (double.IsInfinity(result) && double.IsFinite(x) && double.IsFinite(y))
            throw new PyOverflowError("math range error");
        return result;
    }
}

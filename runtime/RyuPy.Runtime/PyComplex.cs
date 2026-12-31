// 原生有限复数：每次构造保留两个有符号的 binary64 分量和独立 Python 对象身份。
// 不使用 CLR 隐式数值转换、Complex.ToString 或按名称猜测用户类型。
using System;

namespace RyuPy.Runtime;

internal sealed class PyComplex
{
    internal double Real { get; }
    internal double Imag { get; }

    private PyComplex(double real, double imag)
    {
        if (!double.IsFinite(real) || !double.IsFinite(imag))
            throw new PyNotImplementedError("non-finite complex values are not supported");
        Real = real;
        Imag = imag;
    }

    internal static PyComplex Construct(object?[] args, string[] names, object?[] values)
    {
        int count = args.Length + names.Length;
        if (count > 2) throw new PyTypeError($"complex() takes at most 2 arguments ({count} given)");
        bool hasReal = args.Length > 0, hasImag = args.Length > 1;
        object? real = hasReal ? args[0] : 0L;
        object? imag = hasImag ? args[1] : 0L;
        for (int i = 0; i < names.Length; i++)
        {
            switch (names[i])
            {
                case "real":
                    if (hasReal) throw new PyTypeError("argument for complex() given by name ('real') and position (1)");
                    real = values[i];
                    hasReal = true;
                    break;
                case "imag":
                    if (hasImag) throw new PyTypeError("complex() got multiple values for argument 'imag'");
                    imag = values[i];
                    hasImag = true;
                    break;
                default:
                    throw new PyTypeError($"'{names[i]}' is an invalid keyword argument for complex()");
            }
        }
        if (real is string or PyStringInstance)
        {
            if (hasImag) throw new PyTypeError("complex() can't take second arg if first is a string");
            throw new PyNotImplementedError("complex() string parsing is not supported");
        }
        if (imag is string or PyStringInstance) throw new PyTypeError("complex() second arg can't be a string");
        if (!hasImag && real is PyComplex unchanged) return unchanged;
        // 不能无条件加零：complex(-0., -0.) 的两个符号都必须保留。
        double x = real is PyComplex a ? a.Real : Scalar(real, true);
        double y = imag is PyComplex b ? b.Real : Scalar(imag, false);
        if (imag is PyComplex second) x -= second.Imag;
        if (real is PyComplex first) y += first.Imag;
        return new PyComplex(x, y);
    }

    private static double Scalar(object? value, bool first)
    {
        if (PyInt.IsInt(value) || value is double)
        {
            double number = PyDivmodBuiltin.AsFloat(value!);
            if (!double.IsFinite(number))
                throw new PyNotImplementedError("non-finite complex values are not supported");
            return number;
        }
        if (value is PyInstance or PyNativeObject or IPyForeignObject)
            throw new PyNotImplementedError("complex() user and external conversion protocols are not supported");
        throw new PyTypeError(first
            ? $"complex() first argument must be a string or a number, not '{PyRepr.TypeName(value)}'"
            : $"complex() second argument must be a number, not '{PyRepr.TypeName(value)}'");
    }

    internal object Attribute(string name) => name switch
    {
        "real" => Real,
        "imag" => Imag,
        "__class__" => PyType.Get("complex"),
        "conjugate" => PyNativeFunctions.Create(name, [], [], 0, _ => new PyComplex(Real, -Imag)),
        "__complex__" => PyNativeFunctions.Create(name, [], [], 0, _ => this),
        _ => throw new PyAttributeError($"'complex' object has no attribute '{name}'"),
    };

    internal PyComplex Negate() => new(-Real, -Imag);

    internal double Magnitude()
    {
        // 载体构造已保证两个分量有限；复用实数无装箱的补偿范数核心。
        ReadOnlySpan<double> coordinates = stackalloc double[] { Math.Abs(Real), Math.Abs(Imag) };
        double magnitude = PyMathResidualNorm.FiniteNorm(coordinates, Math.Max(coordinates[0], coordinates[1]));
        if (!double.IsFinite(magnitude)) throw new PyOverflowError("absolute value too large");
        return magnitude;
    }

    internal string Display()
    {
        if (Real == 0 && !double.IsNegative(Real)) return Part(Imag) + "j";
        string sign = double.IsNegative(Imag) ? "" : "+";
        return $"({Part(Real)}{sign}{Part(Imag)}j)";
    }

    private static string Part(double number)
    {
        string text = PyFormat.FloatRepr(number);
        return text.EndsWith(".0", StringComparison.Ordinal) ? text[..^2] : text;
    }

    internal bool SameNumber(object? other) => other is PyComplex z
        ? Real == z.Real && Imag == z.Imag
        : Imag == 0 && (other is double || PyInt.IsInt(other)) && PyHash.Equal(Real, other);

    internal static PyComplex Binary(int op, object a, object b)
    {
        if (op == PyOps.Pow) throw new PyNotImplementedError("complex exponentiation is not supported");
        var x = a as PyComplex;
        var y = b as PyComplex;
        double r = x?.Real ?? Scalar(a, true), i = x?.Imag ?? 0;
        double s = y?.Real ?? Scalar(b, false), j = y?.Imag ?? 0;
        return op switch
        {
            PyOps.Add => new(r + s, i + j),
            PyOps.Sub => new(r - s, i - j),
            PyOps.Mul => new(r * s - i * j, r * j + i * s),
            PyOps.TrueDiv => Divide(r, i, s, j),
            _ => throw new PyNotImplementedError("unsupported complex operator"),
        };
    }

    private static PyComplex Divide(double r, double i, double s, double j)
    {
        // 按较大分量做比值，避免直接构造 s*s+j*j；两支的运算顺序决定零的符号。
        if (s == 0 && j == 0) throw new PyZeroDivisionError("complex division by zero");
        bool useReal = Math.Abs(s) >= Math.Abs(j);
        double ratio = useReal ? j / s : s / j;
        double denom = useReal ? s + j * ratio : s * ratio + j;
        if (!double.IsFinite(denom)) throw new PyNotImplementedError("overflowing complex divisor is not supported");
        return useReal
            ? new((r + i * ratio) / denom, (i - r * ratio) / denom)
            : new((r * ratio + i) / denom, (i * ratio - r) / denom);
    }
}

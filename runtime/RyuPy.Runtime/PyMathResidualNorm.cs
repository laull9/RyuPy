using System;

namespace RyuPy.Runtime;

/// <summary>实数 math 的 IEEE 余数与欧氏范数；保持原生数值转换和位置参数合同。</summary>
internal static class PyMathResidualNorm
{
    internal static double Remainder(double x, double y)
    {
        if (double.IsNaN(x)) return x;
        if (double.IsNaN(y)) return y;
        if (double.IsInfinity(x) || y == 0) throw new PyValueError("math domain error");
        if (double.IsInfinity(y)) return x;

        double ax = Math.Abs(x), ay = Math.Abs(y);
        double mod = ax % ay;
        // 与补数比较避免 ay/2 在次正规数处舍入；较大的余数取负补数。
        double complement = ay - mod;
        double residual;
        if (mod < complement) residual = mod;
        else if (mod > complement) residual = -complement;
        else
        {
            // 精确中点：ax-mod 是整倍数；先减中点再折半并对 ay 取模，
            // 得到零（偶倍数）或 mod（奇倍数），不表示可能失精的商。
            residual = mod - 2.0 * ((0.5 * (ax - mod)) % ay);
        }
        return Math.CopySign(1.0, x) * residual;
    }

    internal static double Fmod(double x, double y)
    {
        if (double.IsNaN(x)) return x;
        if (double.IsNaN(y)) return y;
        if (double.IsInfinity(x) || y == 0) throw new PyValueError("math domain error");
        if (double.IsInfinity(y)) return x;
        double result = x % y;
        return result == 0 ? Math.CopySign(0.0, x) : result;
    }

    internal static PyFunction CreateHypot()
    {
        // 与 gcd/lcm 相同：调用入口已有真实位置参数，不构造新的 *args 绑定或授权。
        var signature = PySignature.Create("hypot", ["coordinates"], ["varpos"], ["0"]);
        var function = new PyFunction("hypot", signature, (_, args, names, _) =>
        {
            if (names.Length != 0)
                throw (PyBaseException)PyErrors.PrepareRaise(new PyTypeError("math.hypot() takes no keyword arguments"));
            return Hypot(args);
        }, [], false);
        PyOps.FunctionModule(function, "math");
        return function;
    }

    private static double Hypot(object?[] args)
    {
        if (args.Length == 0) return 0.0;
        Span<double> coordinates = args.Length <= 16 ? stackalloc double[args.Length] : new double[args.Length];
        double maximum = 0;
        bool nan = false;
        // 即便前项无穷或 NaN，也必须转换全部后项；任何真实转换错误立即传播。
        for (int i = 0; i < args.Length; i++)
        {
            double value = Math.Abs(PyMathConversion.Real(args[i]));
            coordinates[i] = value;
            if (double.IsNaN(value)) nan = true;
            if (value > maximum) maximum = value;
        }
        if (double.IsInfinity(maximum)) return maximum;
        if (nan) return double.NaN;
        return FiniteNorm(coordinates, maximum);
    }

    // 调用方已完成非负、有限坐标和最大值的校验；复数可直接复用二元无装箱核心。
    internal static double FiniteNorm(ReadOnlySpan<double> coordinates, double maximum)
    {
        if (maximum == 0 || coordinates.Length == 1) return maximum;

        // 以 2 的整数幂缩放到最大值位于 [0.5, 1)，避免计算不可表示的缩放因子。
        // ScaleB 也直接覆盖最小次正规数与接近 MaxValue 的输入。
        int exponent = Math.ILogB(maximum) + 1;
        double sum = 1.0, productError = 0.0, sumError = 0.0;
        foreach (double coordinate in coordinates)
        {
            double scaled = Math.ScaleB(coordinate, -exponent);
            double square = scaled * scaled;
            // FMA 只用于求已舍入平方的残差；FastTwoSum 因 sum >= 1 >= square 成立。
            productError += Math.FusedMultiplyAdd(scaled, scaled, -square);
            double next = sum + square;
            sumError += (sum - next) + square;
            sum = next;
        }
        double high = sum - 1.0;
        double low = productError + sumError;
        double root = Math.Sqrt(high + low);
        // 一次平方根微分校正：以融合乘加保留 high-root² 的消减残差。
        double residual = Math.FusedMultiplyAdd(-root, root, high) + low;
        root += residual / (2.0 * root);
        // 有限范数溢出按 hypot 的浮点合同返回 +inf，而非 math range error。
        return Math.ScaleB(root, exponent);
    }
}

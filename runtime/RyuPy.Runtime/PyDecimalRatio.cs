// Exact rational projection of existing finite Decimal values; no decimal context.
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyDecimalRatio
{
    internal static PyTuple Project(PyDecimal value)
    {
        BigInteger numerator = value.Coefficient;
        if (numerator.IsZero) return new PyTuple([PyOps.BoxInt(0), PyOps.BoxInt(1)]);

        BigInteger denominator = BigInteger.One;
        long exponent = value.Exponent;
        int limit = PyDecimalIntegral.MaximumExpandedDigits;
        if (exponent > 0)
        {
            if (exponent > (long)limit - value.Digits.Length)
                throw PyDecimal.Unsupported("ratio numerator exceeds native decimal expansion limit");
            numerator *= BigInteger.Pow(10, (int)exponent);
        }
        else if (exponent < 0)
        {
            // The unreduced power 10^k has k+1 digits. This is deliberately
            // a conservative expansion bound, even if later reduction would fit.
            // Check before negating the exponent or materializing the denominator.
            if (exponent <= -(long)limit)
                throw PyDecimal.Unsupported("ratio denominator expansion exceeds native decimal expansion limit");
            denominator = BigInteger.Pow(10, (int)-exponent);
            BigInteger common = BigInteger.GreatestCommonDivisor(numerator, denominator);
            numerator /= common;
            denominator /= common;
        }

        if (value.Negative) numerator = -numerator;
        return new PyTuple([SmallOrWide(numerator), SmallOrWide(denominator)]);
    }

    private static object SmallOrWide(BigInteger value) =>
        value >= long.MinValue && value <= long.MaxValue ? PyOps.BoxInt((long)value) : value;
}

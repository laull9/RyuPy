// Finite, context-independent integer projections of the exact decimal representation.
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyDecimalIntegral
{
    // Only positive-scale expansion creates digits not already present in the input.
    // Bound the resulting materialization explicitly; do not turn a resource hold
    // into an approximate answer or claim a CPython MemoryError.
    internal const int MaximumExpandedDigits = 1_000_000;

    internal static object Project(PyDecimal value, string operation)
    {
        BigInteger coefficient = value.Coefficient;
        if (coefficient.IsZero) return 0L;

        BigInteger magnitude;
        bool fractional = false;
        long exponent = value.Exponent;
        if (exponent >= 0)
        {
            if (exponent == 0) magnitude = coefficient;
            else
            {
                if (exponent > (long)MaximumExpandedDigits - value.Digits.Length)
                    throw PyDecimal.Unsupported("integral result exceeds native decimal expansion limit");
                magnitude = coefficient * BigInteger.Pow(10, (int)exponent);
            }
        }
        else if (exponent <= -(long)value.Digits.Length)
        {
            // Every nonzero digit is fractional. In particular, no power or
            // negation of a potentially enormous signed exponent is needed.
            magnitude = BigInteger.Zero;
            fractional = true;
        }
        else
        {
            // Here |exponent| is strictly below the stored digit count (an int).
            BigInteger scale = BigInteger.Pow(10, (int)-exponent);
            magnitude = BigInteger.DivRem(coefficient, scale, out BigInteger remainder);
            fractional = !remainder.IsZero;
        }

        if (fractional && ((operation == "__floor__" && value.Negative)
            || (operation == "__ceil__" && !value.Negative)))
            magnitude += BigInteger.One;

        return PyInt.Normalize(value.Negative ? -magnitude : magnitude);
    }
}

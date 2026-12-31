using System;
using System.Numerics;

namespace RyuPy.Runtime;

/// <summary>Exact decimal nearest-even rounding for ordinary primitive Python numbers.</summary>
internal static class PyPrimitiveRound
{
    // Leave custom/foreign number and digit protocols to the existing dispatch.
    internal static bool TryInvoke(object? number, object? digits, out object? result)
    {
        result = null;
        if (number is not (bool or int or long or BigInteger or double))
            return false;
        bool omitted = digits is null or PyNone;
        BigInteger precision = BigInteger.Zero;
        if (!omitted)
        {
            if (digits is bool or int or long or BigInteger)
                precision = PyInt.ToBigInteger(digits);
            else if (IsKnownInvalidDigits(digits!))
                throw new PyTypeError($"'{PyRepr.TypeName(digits)}' object cannot be interpreted as an integer");
            else
                return false;
        }

        if (number is double value)
        {
            if (omitted)
            {
                if (double.IsNaN(value))
                    throw new PyValueError("cannot convert float NaN to integer");
                if (double.IsInfinity(value))
                    throw new PyOverflowError("cannot convert float infinity to integer");
                PyFiniteNumericHash.Decompose(value, out BigInteger m, out int e, out bool negative);
                BigInteger integer = ScaledInteger(m, e, 0);
                result = PyInt.Normalize(negative ? -integer : integer);
            }
            else if (!double.IsFinite(value) || precision > 323 || value == 0)
                result = number;
            else if (precision < -308)
                result = Math.CopySign(0.0, value);
            else
                result = RoundFloat(value, (int)precision);
            return true;
        }

        BigInteger n = PyInt.ToBigInteger(number);
        if (omitted || precision.Sign >= 0 || n.IsZero)
            result = PyInt.Normalize(n);
        else
        {
            BigInteger magnitude = BigInteger.Abs(n);
            BigInteger places = -precision;
            // 10^k > 2^(3k). If this is already larger than twice the
            // magnitude, nearest-even is zero without constructing 10^k.
            if (3 * places >= (BigInteger)magnitude.GetBitLength() + 1)
                result = 0L;
            else
            {
                // Remaining scale is bounded by the input integer bit length;
                // the only hold is an exponent beyond the CLR BigInteger API.
                if (places > int.MaxValue)
                    throw new PyNotImplementedError("round integer precision exceeds native BigInteger exponent capacity");
                BigInteger scale = BigInteger.Pow(10, (int)places);
                BigInteger rounded = NearestEven(magnitude, scale) * scale;
                result = PyInt.Normalize(n.Sign < 0 ? -rounded : rounded);
            }
        }
        return true;
    }

    private static bool IsKnownInvalidDigits(object value)
    {
        // Exact ordinary CLR-backed Python types only, never a user/foreign subclass.
        Type t = value.GetType();
        return t == typeof(string) || t == typeof(double) || t == typeof(float)
            || t == typeof(PyComplex) || t == typeof(PyList) || t == typeof(PyDict)
            || t == typeof(PyTuple) || t == typeof(PySet) || t == typeof(PyFrozenSet)
            || t == typeof(PyBytes) || t == typeof(PyByteArray) || t == typeof(PyRange)
            || t == typeof(PySlice);
    }

    private static double RoundFloat(double value, int digits)
    {
        PyFiniteNumericHash.Decompose(value, out BigInteger m, out int e, out bool negative);
        BigInteger rounded = ScaledInteger(m, e, digits);
        if (digits >= 0)
            return ToBinary64(rounded, BigInteger.Pow(10, digits), negative);
        return ToBinary64(rounded * BigInteger.Pow(10, -digits), BigInteger.One, negative);
    }

    // Exact nearest-even integer to m * 2^e * 10^digits. Float precision
    // is bounded to [-308, 323], so all intermediate integers are small.
    private static BigInteger ScaledInteger(BigInteger m, int e, int digits)
    {
        BigInteger numerator = m;
        BigInteger denominator = BigInteger.One;
        if (digits >= 0) numerator *= BigInteger.Pow(5, digits);
        else denominator = BigInteger.Pow(5, -digits);
        int shift = e + digits;
        if (shift >= 0) numerator <<= shift;
        else denominator <<= -shift;
        return NearestEven(numerator, denominator);
    }

    private static BigInteger NearestEven(BigInteger numerator, BigInteger denominator)
    {
        BigInteger q = BigInteger.DivRem(numerator, denominator, out BigInteger r);
        int half = (r << 1).CompareTo(denominator);
        return half > 0 || (half == 0 && !q.IsEven) ? q + 1 : q;
    }

    // Convert the exact decimal rational to nearest binary64 directly. Casting
    // numerator to double before dividing would add a second rounding/overflow.
    private static double ToBinary64(BigInteger n, BigInteger d, bool negative)
    {
        ulong sign = negative ? 1UL << 63 : 0;
        if (n.IsZero) return BitConverter.Int64BitsToDouble(unchecked((long)sign));

        int e = checked((int)(n.GetBitLength() - d.GetBitLength()));
        // Bit-length difference is either floor(log2(n/d)) or one above it.
        if (e >= 0 ? n < (d << e) : (n << -e) < d) e--;

        BigInteger significand;
        ulong bits;
        if (e < -1022)
        {
            significand = NearestEven(n << 1074, d);
            // 2^52 is exactly the smallest normal encoding; zero keeps sign.
            bits = (ulong)significand;
        }
        else
        {
            if (e > 1023) throw new PyOverflowError("rounded value too large to represent");
            int shift = 52 - e;
            significand = shift >= 0 ? NearestEven(n << shift, d) : NearestEven(n, d << -shift);
            if (significand == (BigInteger.One << 53))
            {
                significand >>= 1;
                e++;
            }
            if (e > 1023) throw new PyOverflowError("rounded value too large to represent");
            bits = ((ulong)(e + 1023) << 52) | (ulong)(significand - (BigInteger.One << 52));
        }
        return BitConverter.Int64BitsToDouble(unchecked((long)(bits | sign)));
    }
}

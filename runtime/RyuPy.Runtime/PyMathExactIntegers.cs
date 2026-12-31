// math.gcd/lcm的任意精度整数协议：按真实参数顺序类型级转换，即使数值结果已经确定也不截断回调。
using System.Numerics;

namespace RyuPy.Runtime;

internal static class PyMathExactIntegers
{
    internal static PyFunction Create(bool lcm)
    {
        string name = lcm ? "lcm" : "gcd";
        var signature = PySignature.Create(name, ["integers"], ["varpos"], ["0"]);
        // 调用入口已经展开位置参数，无需为变参再构造PyTuple。关键字拒绝在任何__index__调用前完成。
        var function = new PyFunction(name, signature, (_, args, names, _) =>
        {
            if (names.Length != 0) throw Own(new PyTypeError($"math.{name}() takes no keyword arguments"));
            return Calculate(lcm, args);
        }, [], false);
        PyOps.FunctionModule(function, "math");
        return function;
    }

    internal static PyFunction CreateIsqrt()
    {
        var signature = PySignature.Create("isqrt", ["n"], ["posonly"], ["0"]);
        var function = new PyFunction("isqrt", signature, (_, args, names, _) =>
        {
            // CPython METH_O: reject keywords and arity before invoking the index protocol.
            if (names.Length != 0)
                throw Own(new PyTypeError("math.isqrt() takes no keyword arguments"));
            if (args.Length != 1)
                throw Own(new PyTypeError($"math.isqrt() takes exactly one argument ({args.Length} given)"));
            return Isqrt(Index(args[0]));
        }, [], false);
        PyOps.FunctionModule(function, "math");
        return function;
    }

    private static object Isqrt(BigInteger n)
    {
        if (n.Sign < 0)
            throw Own(new PyValueError("isqrt() argument must be nonnegative"));
        if (n <= BigInteger.One) return PyInt.Box((long)n);

        // Start above the exact root. Integer Newton steps decrease until floor(sqrt(n));
        // unlike floating point, both perfect-square boundaries and wide integers remain exact.
        long bits = n.GetBitLength();
        long shift = bits / 2 + bits % 2;
        if (shift > int.MaxValue)
            throw Own(new PyNotImplementedError("native math.isqrt shift exceeds supported integer width"));
        BigInteger x = BigInteger.One << (int)shift;
        while (true)
        {
            BigInteger y = (x + n / x) >> 1;
            if (y >= x)
                return x <= long.MaxValue ? PyInt.Box((long)x) : (object)x;
            x = y;
        }
    }

    private static object Calculate(bool lcm, object?[] args)
    {
        BigInteger result = lcm ? BigInteger.One : BigInteger.Zero;
        foreach (object? input in args)
        {
            BigInteger value = BigInteger.Abs(Index(input));
            if (lcm)
            {
                // 已经为0的结果仍须先转换每个参数；先除最大公约数以避免无必要的大乘积。
                if (result.IsZero) continue;
                result = value.IsZero ? BigInteger.Zero
                    : result / BigInteger.GreatestCommonDivisor(result, value) * value;
            }
            else if (!result.IsOne)
                result = BigInteger.GreatestCommonDivisor(result, value);
        }
        // 正整数的窄结果回到既有装箱缓存；宽结果保精确BigInteger，不经过float或ssize_t。
        return result <= long.MaxValue ? PyInt.Box((long)result) : (object)result;
    }

    private static BigInteger Index(object? value)
    {
        if (!PyInt.IsInt(value))
        {
            // 不把foreign的__int__/标量转换当成__index__；未认证的混合执行域明确拒绝。
            if (value is IPyForeignObject || value is PyInstance { ForeignInstance: not null })
                throw Own(new PyNotImplementedError("native math integer protocol for foreign values is not supported"));
            if (!PyIndexSlot.TryInvoke(value, out object? integer))
                throw Own(new PyTypeError($"'{PyRepr.TypeName(value)}' object cannot be interpreted as an integer"));
            if (!PyInt.IsInt(integer))
                throw Own(new PyTypeError($"__index__ returned non-int (type {PyRepr.TypeName(integer)})"));
            if (integer is bool) PyWarnings.IndexReturnedStrictSubclass("bool");
            value = integer;
        }
        return PyInt.ToBigInteger(value!);
    }

    // 既有用户回调、描述符与警告处理的异常保持原身份，只准备本API新建的错误。
    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);
}

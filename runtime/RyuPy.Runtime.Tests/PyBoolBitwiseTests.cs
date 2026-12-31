using System.Numerics;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

public class PyBoolBitwiseTests
{
    private static readonly int[] Ops = [PyOps.BitAnd, PyOps.BitOr, PyOps.BitXor];

    private static object Leaf(int op, object left, object right) => op switch
    {
        PyOps.BitAnd => PyInt.BitAnd(left, right),
        PyOps.BitOr => PyInt.BitOr(left, right),
        PyOps.BitXor => PyInt.BitXor(left, right),
        _ => throw new ArgumentException(nameof(op)),
    };

    private static BigInteger Expected(int op, BigInteger left, BigInteger right) => op switch
    {
        PyOps.BitAnd => left & right,
        PyOps.BitOr => left | right,
        PyOps.BitXor => left ^ right,
        _ => throw new ArgumentException(nameof(op)),
    };

    [Fact]
    public void BothBoolReturnCanonicalBooleanAcrossAllOrdinaryPaths()
    {
        foreach (bool left in new[] { false, true })
        foreach (bool right in new[] { false, true })
        foreach (int op in Ops)
        {
            object a = PyOps.BoxBool(left), b = PyOps.BoxBool(right);
            bool answer = !Expected(op, left ? 1 : 0, right ? 1 : 0).IsZero;
            object expected = PyOps.BoxBool(answer);
            foreach (object value in new[]
            {
                Leaf(op, a, b),
                PyOps.Binary(op, a, b),
                PyOps.InPlaceBinary(op, a, b),
                PyPic.Binary(0, op, a, b),
            })
            {
                Assert.Equal(answer, Assert.IsType<bool>(value));
                Assert.Same(expected, value);
            }
        }
    }

    [Fact]
    public void MixedAndWideIntegersKeepIntegerResultsInBothOrders()
    {
        object[] integers = [0L, 1L, 2L, -7L, (BigInteger.One << 80) + 3,
            -(BigInteger.One << 80) - 3];
        foreach (bool flag in new[] { false, true })
        foreach (object integer in integers)
        foreach (int op in Ops)
        foreach (bool reverse in new[] { false, true })
        {
            object boxed = PyOps.BoxBool(flag);
            object a = reverse ? integer : boxed, b = reverse ? boxed : integer;
            BigInteger expected = Expected(op, PyInt.ToBigInteger(a), PyInt.ToBigInteger(b));
            foreach (object value in new[]
            {
                Leaf(op, a, b), PyOps.Binary(op, a, b),
                PyOps.InPlaceBinary(op, a, b), PyPic.Binary(0, op, a, b),
            })
            {
                Assert.IsNotType<bool>(value);
                Assert.Equal(expected, PyInt.ToBigInteger(value));
                if (expected >= long.MinValue && expected <= long.MaxValue)
                    Assert.IsType<long>(value);
                else
                    Assert.IsType<BigInteger>(value);
            }
        }
    }

    [Fact]
    public void OtherBooleanArithmeticAndShiftsStillProduceIntegers()
    {
        foreach (bool left in new[] { false, true })
        foreach (bool right in new[] { false, true })
        {
            object a = PyOps.BoxBool(left), b = PyOps.BoxBool(right);
            long x = left ? 1 : 0, y = right ? 1 : 0;
            Assert.Equal(x + y, Assert.IsType<long>(PyOps.Binary(PyOps.Add, a, b)));
            Assert.Equal(x - y, Assert.IsType<long>(PyOps.Binary(PyOps.Sub, a, b)));
            Assert.Equal(x * y, Assert.IsType<long>(PyOps.Binary(PyOps.Mul, a, b)));
            Assert.Equal(x << (int)y, Assert.IsType<long>(PyOps.Binary(PyOps.LShift, a, b)));
            Assert.Equal(x >> (int)y, Assert.IsType<long>(PyOps.Binary(PyOps.RShift, a, b)));
        }
    }
}

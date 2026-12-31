// 有限复数载体的首切边界：只用公开运行时入口，拒绝静默截断或改写特殊值。
using System;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

public class PyComplexTests
{
    private static object Number(params object?[] args) =>
        PyOps.CallValue(PyOps.TypeObject("complex"), args, [], [])!;

    [Fact]
    public void CanonicalTypeAndKeysUseNumericSemantics()
    {
        var z = Number(1L, -0.0);
        Assert.Same(PyOps.TypeObject("complex"), PyObject.TypeOf(z));
        Assert.Same(z, Number(z));
        Assert.True(double.IsNegative(Assert.IsType<double>(PyObject.GetAttr(z, "imag"))));
        Assert.True(PyHash.Equal(z, true));
        Assert.Equal(PyHash.Of(1L), PyHash.Of(z));
        Assert.False(PyHash.Equal(Number(9007199254740993L), 9007199254740993L));
        Assert.Equal(-2L, PyHash.Of(Number(-1L)));
        Assert.Equal(-2L, PyHash.Of(Number(-1000004L, 1L)));
    }

    [Fact]
    public void UnsupportedInputsAndPowerNeverSilentlyPromoteOrDropComponents()
    {
        foreach (object value in new object[] { "2+4j", double.NaN, double.PositiveInfinity,
            new PyInstance(new PyClass("NumberLike")) })
            Assert.Throws<PyNotImplementedError>(() => Number(value));
        var z = Number(2L, 3L);
        Assert.Throws<PyNotImplementedError>(() => PyOps.Binary(PyOps.Pow, z, 2L));
        Assert.Throws<PyNotImplementedError>(() => PyOps.Binary(PyOps.Mul, Number(double.MaxValue), 2L));
        Assert.Throws<PyZeroDivisionError>(() => PyOps.Binary(PyOps.TrueDiv, z, Number()));
        Assert.Throws<PyTypeError>(() => PyOps.ToFloatValue(z));
        Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(z, "real", 5L));
    }

    private static double Absolute(double real, double imag) =>
        Assert.IsType<double>(PyOps.CallBuiltin("abs", [Number(real, imag)], [], []));

    [Fact]
    public void FiniteMagnitudeUsesCompensatedNormAtDifferentScales()
    {
        Assert.Equal(0.1414213562373095, Absolute(0.1, 0.1));
        Assert.Equal(0.1414213562373095, Absolute(-0.1, 0.1));
        Assert.Equal(2.7424553928260496e-114, Absolute(-2.0594374414404745e-114, -1.811016014957845e-114));
        Assert.Equal(2.7424553928260496e-114, Absolute(1.811016014957845e-114, -2.0594374414404745e-114));
        Assert.Equal(7.636844469301611e-277, Absolute(-2.176922981597995e-278, -7.633741121601158e-277));
        Assert.Equal(7.513790376146528e-281, Absolute(7.495276463755537e-281, 5.271399705433837e-282));
        Assert.Equal(9.889719146069261e182, Absolute(-9.69095910839936e182, 1.9727788389630512e182));
        Assert.Equal(1.8164812679355425e211, Absolute(-1.3594652666108675e211, -1.2047648673659767e211));
    }

    [Fact]
    public void FiniteMagnitudeRetainsZeroSubnormalAndOverflowContracts()
    {
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Absolute(-0.0, -0.0)));
        Assert.Equal(5.0, Absolute(-3.0, 4.0));
        Assert.Equal(double.Epsilon, Absolute(double.Epsilon, double.Epsilon));
        Assert.Equal(2 * double.Epsilon, Absolute(double.Epsilon, 2 * double.Epsilon));
        double minNormal = Math.ScaleB(1.0, -1022);
        Assert.Equal(3.1467296279827175e-308, Absolute(minNormal, minNormal));
        Assert.Equal(double.MaxValue, Absolute(double.MaxValue, double.Epsilon));
        Assert.Equal(1.7974654377762039e308, Absolute(1.271e308, 1.271e308));
        Assert.Equal("absolute value too large", Assert.Throws<PyOverflowError>(() =>
            Absolute(double.MaxValue, double.MaxValue)).Message);
        Assert.Equal("absolute value too large", Assert.Throws<PyOverflowError>(() =>
            Absolute(1.272e308, 1.272e308)).Message);
    }
}

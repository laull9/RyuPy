// 有限复数载体的首切边界：只用公开运行时入口，拒绝静默截断或改写特殊值。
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
}

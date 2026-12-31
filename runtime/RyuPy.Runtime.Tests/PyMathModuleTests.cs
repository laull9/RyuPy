// math 每个首批 API 的数值、参数与 Python 异常边界；不把平台 libm 末位差异当语义错误。
using System;
using System.Collections.Generic;
using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyMathModuleTests
{
    private static readonly Dictionary<string, object?> Attributes = PyMathModule.CreateAttributes();
    private static object? Call(string name, params object?[] args) => PyOps.CallValue(Attributes[name], args, [], []);
    private static double Float(string name, params object?[] args) => Assert.IsType<double>(Call(name, args));

    [Fact]
    public void ScalarFunctionsAndConstantsUseRealNumbers()
    {
        Assert.Equal(3.0, Float("sqrt", 9L));
        Assert.Equal(2.5, Float("fabs", -2.5));
        Assert.Equal(1.0, Float("exp", 0L));
        Assert.Equal(0.0, Float("sin", 0L));
        Assert.Equal(1.0, Float("cos", 0L));
        Assert.Equal(0.0, Float("tan", 0L));
        Assert.Equal(8.0, Float("pow", 2L, 3L));
        Assert.InRange(Math.Abs(Float("log", 8L, 2L) - 3), 0, 1e-12);
        Assert.Equal(2.0, Float("log10", 100L));
        Assert.Equal(Math.PI, Attributes["pi"]); Assert.Equal(Math.E, Attributes["e"]);
        Assert.Equal(2 * Math.PI, Attributes["tau"]);
        Assert.Equal(true, Call("isfinite", 1L)); Assert.Equal(false, Call("isfinite", double.NaN));
        Assert.Equal(true, Call("isinf", double.NegativeInfinity)); Assert.Equal(false, Call("isinf", double.NaN));
        Assert.Equal(true, Call("isnan", double.NaN)); Assert.Equal(false, Call("isnan", 0L));
    }

    [Fact]
    public void DomainAndRangeErrorsDoNotLeakClrNanOrInfinity()
    {
        foreach (string name in new[] { "sqrt", "log", "log10" })
            Assert.Throws<PyValueError>(() => Call(name, -1.0));
        foreach (string name in new[] { "sin", "cos", "tan" })
            Assert.Throws<PyValueError>(() => Call(name, double.PositiveInfinity));
        Assert.Throws<PyOverflowError>(() => Call("exp", 1000.0));
        Assert.Throws<PyOverflowError>(() => Call("pow", 1e308, 2.0));
        Assert.Throws<PyValueError>(() => Call("pow", -2.0, 0.5));
        Assert.Throws<PyValueError>(() => Call("pow", 0.0, -1.0));
        Assert.Throws<PyValueError>(() => Call("log", 2L, 0L));
        Assert.Throws<PyZeroDivisionError>(() => Call("log", double.NaN, 1L));
        Assert.Throws<PyTypeError>(() => Call("log", 2L, PyNone.Instance));
        Assert.Equal(0.0, Float("exp", -1000.0));
    }

    [Fact]
    public void NanInfinityAndSignedZeroFollowEachApi()
    {
        foreach (string name in new[] { "sqrt", "fabs", "exp", "sin", "cos", "tan", "log", "log10" })
            Assert.True(double.IsNaN(Float(name, double.NaN)));
        Assert.Equal(double.PositiveInfinity, Float("sqrt", double.PositiveInfinity));
        Assert.Equal(double.PositiveInfinity, Float("exp", double.PositiveInfinity));
        Assert.Equal(0.0, Float("exp", double.NegativeInfinity));
        Assert.Equal(1.0, Float("pow", double.NaN, 0L));
        Assert.Equal(1.0, Float("pow", 1L, double.NaN));
        Assert.Equal(double.PositiveInfinity, Float("pow", -0.0, double.NegativeInfinity));
        Assert.Equal(double.PositiveInfinity, Float("pow", double.NegativeInfinity, 0.5));
        Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Float("sqrt", -0.0)));
        Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Float("sin", -0.0)));
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("fabs", -0.0)));
    }

    [Fact]
    public void IntegralFunctionsKeepBigIntegersAndRejectNonFiniteFloats()
    {
        BigInteger large = BigInteger.Pow(10, 1000);
        foreach (string name in new[] { "floor", "ceil", "trunc" })
        {
            Assert.Equal(large, Call(name, large));
            Assert.Equal(1L, Call(name, true));
            Assert.Throws<PyValueError>(() => Call(name, double.NaN));
            Assert.Throws<PyOverflowError>(() => Call(name, double.PositiveInfinity));
            Assert.Equal(new BigInteger(1e100), Call(name, 1e100));
        }
        Assert.Equal(-2L, Call("floor", -1.2)); Assert.Equal(-1L, Call("ceil", -1.2));
        Assert.Equal(-1L, Call("trunc", -1.2));
        Assert.InRange(Math.Abs(Float("log10", large) - 1000), 0, 1e-10);
        Assert.InRange(Math.Abs(Float("log", large) - 1000 * Math.Log(10)), 0, 1e-10);
        foreach (string name in new[] { "sqrt", "fabs", "isfinite", "isinf", "isnan" })
            Assert.Throws<PyOverflowError>(() => Call(name, large));
    }

    [Fact]
    public void NumericProtocolsAreSingleCallStrictAndOrdered()
    {
        int calls = 0;
        var floating = Protocol("__float__", () => { calls++; return 4.0; });
        Assert.Equal(2.0, Float("sqrt", floating)); Assert.Equal(1, calls);
        Assert.Equal(2.0, Float("sqrt", Protocol("__index__", () => 4L)));
        Assert.Equal(2L, Call("floor", Protocol("__float__", () => 2.5)));
        Assert.Equal(3L, Call("ceil", Protocol("__index__", () => 3L)));
        Assert.Throws<PyTypeError>(() => Call("sqrt", Protocol("__float__", () => 4L)));
        Assert.Throws<PyTypeError>(() => Call("sqrt", Protocol("__index__", () => 4.0)));
        Assert.Throws<PyTypeError>(() => Call("trunc", floating));
        foreach (string name in new[] { "floor", "ceil", "trunc" })
            Assert.Equal("custom", Call(name, Protocol("__" + name + "__", () => "custom")));
        Assert.Throws<PyValueError>(() => Call("sqrt", Protocol("__float__", () => throw new PyValueError("user"))));
    }

    [Fact]
    public void AllFunctionsRejectStringsKeywordsAndBadArity()
    {
        foreach (var pair in Attributes)
        {
            if (pair.Value is not PyFunction) continue;
            // gcd/lcm 是经过双版本CP核实的变参整数函数；其余原固定元函数仍验证0/3参数拒绝。
            if (pair.Key is "gcd" or "lcm")
            {
                Assert.Equal(pair.Key == "gcd" ? 0L : 1L, Call(pair.Key));
                Assert.Equal(pair.Key == "gcd" ? 1L : 6L, Call(pair.Key, 1L, 2L, 3L));
            }
            else if (pair.Key == "hypot")
            {
                Assert.Equal(0.0, Call(pair.Key));
                Assert.Equal(13.0, Call(pair.Key, 3L, 4L, 12L));
            }
            else
            {
                Assert.Throws<PyTypeError>(() => Call(pair.Key));
                Assert.Throws<PyTypeError>(() => Call(pair.Key, 1L, 2L, 3L));
            }
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(pair.Value, [], ["x"], [1L]));
            Assert.Throws<PyTypeError>(() => Call(pair.Key, "2"));
        }
    }

    [Fact]
    public void InverseAndHyperbolicRealFiniteResultsMatchOracleWithinFourUlps()
    {
        foreach (var (name, input, expected) in new (string, double, double)[]
        {
            ("asin", 0.25, 0.25268025514207865),
            ("acos", 0.25, 1.318116071652818),
            ("atan", 0.25, 0.24497866312686414),
            ("tanh", 0.25, 0.24491866240370913),
            ("asinh", 0.25, 0.24746646154726346),
            ("asinh", double.MaxValue, 710.4758600739439),
            ("acosh", 1.0000000000000002, 2.1073424255447017e-08),
            ("acosh", 2.0, 1.3169578969248166),
            ("atanh", 0.25, 0.25541281188299536),
            ("atanh", 0.9999999999999999, 18.714973875118524),
            ("sinh", 710.0, 1.1169973830808557e308),
            ("cosh", 710.0, 1.1169973830808557e308),
            ("degrees", 0.25, 14.32394487827058),
            ("radians", 0.25, 0.004363323129985824),
        })
        {
            double actual = Float(name, input);
            double ulp = Math.Abs(Math.BitIncrement(expected) - expected);
            Assert.InRange(Math.Abs(actual - expected), 0, 4 * ulp);
        }
        foreach (string name in new[] { "asin", "atan", "sinh", "tanh", "asinh", "atanh" })
        {
            Assert.Equal(double.Epsilon, Float(name, double.Epsilon));
            Assert.Equal(-double.Epsilon, Float(name, -double.Epsilon));
            Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Float(name, -0.0)));
        }
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("acos", 1.0)));
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("acosh", 1.0)));
        Assert.Equal(1.0, Float("cosh", -0.0));
    }

    [Fact]
    public void ScalarAngleDomainRangeAndNonfiniteBehaviorRemainDistinct()
    {
        foreach (string name in new[] { "asin", "acos", "atanh" })
        {
            foreach (double invalid in new[] { -1.0000000000000002, 1.0000000000000002,
                double.NegativeInfinity, double.PositiveInfinity })
                Assert.Equal("math domain error", Assert.Throws<PyValueError>(() => Call(name, invalid)).PyMessage);
        }
        foreach (double invalid in new[] { -1.0, 0.0, 0.9999999999999999, double.NegativeInfinity })
            Assert.Throws<PyValueError>(() => Call("acosh", invalid));
        Assert.Throws<PyValueError>(() => Call("atanh", 1.0));
        Assert.Throws<PyValueError>(() => Call("atanh", -1.0));
        foreach (string name in new[] { "sinh", "cosh" })
        {
            foreach (double invalid in new[] { 711.0, -711.0, double.MaxValue, -double.MaxValue })
                Assert.Equal("math range error", Assert.Throws<PyOverflowError>(() => Call(name, invalid)).PyMessage);
        }
        foreach (string name in new[] { "asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh",
            "acosh", "atanh", "degrees", "radians" })
            Assert.True(double.IsNaN(Float(name, double.NaN)));
        Assert.Equal(Math.PI / 2, Float("atan", double.PositiveInfinity));
        Assert.Equal(-Math.PI / 2, Float("atan", double.NegativeInfinity));
        Assert.Equal(double.NegativeInfinity, Float("sinh", double.NegativeInfinity));
        Assert.Equal(double.PositiveInfinity, Float("cosh", double.NegativeInfinity));
        Assert.Equal(-1.0, Float("tanh", double.NegativeInfinity));
        Assert.Equal(1.0, Float("tanh", double.PositiveInfinity));
        Assert.Equal(double.NegativeInfinity, Float("asinh", double.NegativeInfinity));
        Assert.Equal(double.PositiveInfinity, Float("acosh", double.PositiveInfinity));
        Assert.Equal(double.PositiveInfinity, Float("degrees", double.MaxValue));
        Assert.Equal(double.NegativeInfinity, Float("degrees", -double.MaxValue));
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("radians", double.Epsilon)));
        Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Float("radians", -double.Epsilon)));
        Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Float("degrees", -0.0)));
    }

    [Fact]
    public void Atan2AndCopysignUseIeeeSignBitsAtAxesInfinitiesAndNan()
    {
        foreach (var (y, x, expected) in new (double, double, double)[]
        {
            (0.0, 0.0, 0.0), (-0.0, 0.0, -0.0),
            (0.0, -0.0, Math.PI), (-0.0, -0.0, -Math.PI),
            (1.0, 0.0, Math.PI / 2), (-1.0, -0.0, -Math.PI / 2),
            (double.PositiveInfinity, double.PositiveInfinity, Math.PI / 4),
            (double.NegativeInfinity, double.PositiveInfinity, -Math.PI / 4),
            (double.PositiveInfinity, double.NegativeInfinity, 0.75 * Math.PI),
            (double.NegativeInfinity, double.NegativeInfinity, -0.75 * Math.PI),
            (double.PositiveInfinity, -1.0, Math.PI / 2),
            (double.NegativeInfinity, 1.0, -Math.PI / 2),
            (1.0, double.PositiveInfinity, 0.0), (-1.0, double.PositiveInfinity, -0.0),
            (1.0, double.NegativeInfinity, Math.PI), (-1.0, double.NegativeInfinity, -Math.PI),
        })
            Assert.Equal(BitConverter.DoubleToInt64Bits(expected), BitConverter.DoubleToInt64Bits(Float("atan2", y, x)));
        Assert.True(double.IsNaN(Float("atan2", double.NaN, 1.0)));
        Assert.True(double.IsNaN(Float("atan2", double.PositiveInfinity, double.NaN)));
        Assert.Equal(long.MinValue, BitConverter.DoubleToInt64Bits(Float("copysign", 0.0, -0.0)));
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("copysign", -0.0, 1.0)));
        Assert.Equal(-double.Epsilon, Float("copysign", double.Epsilon, -0.0));
        Assert.Equal(double.NegativeInfinity, Float("copysign", double.PositiveInfinity, -1.0));
        // 不依赖宿主公开 NaN 常量的原始符号；显式复制符号后检查真实 NaN 位。
        const long payload = 0x7FF8000000000031L;
        double positiveNan = BitConverter.Int64BitsToDouble(payload);
        double negativeNan = Float("copysign", positiveNan, -1.0);
        Assert.Equal(payload | long.MinValue, BitConverter.DoubleToInt64Bits(negativeNan));
        Assert.Equal(payload, BitConverter.DoubleToInt64Bits(Float("copysign", negativeNan, 1.0)));
        Assert.Equal(-1.0, Float("copysign", 1.0, negativeNan));
        Assert.Equal(1.0, Float("copysign", 1.0, positiveNan));
    }

    [Fact]
    public void NewScalarFunctionsUseExistingRealConversionAndPositionalBinding()
    {
        foreach (string name in new[] { "asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh",
            "acosh", "atanh", "degrees", "radians" })
        {
            double input = name == "acosh" ? 2.0 : 0.25;
            int calls = 0;
            var value = Protocol("__float__", () => { calls++; return input; });
            Assert.Equal(Float(name, input), Float(name, value));
            Assert.Equal(1, calls);
            Assert.Throws<PyTypeError>(() => Call(name, Protocol("__float__", () => 1L)));
            Assert.Throws<PyTypeError>(() => Call(name, Protocol("__index__", () => 1.0)));
            Assert.Throws<PyOverflowError>(() => Call(name, BigInteger.Pow(10, 400)));
            Assert.Equal("sentinel", Assert.Throws<PyValueError>(() =>
                Call(name, Protocol("__float__", () => throw new PyValueError("sentinel")))).PyMessage);
        }
        foreach (string name in new[] { "atan2", "copysign" })
        {
            var calls = new List<string>();
            var left = Protocol("__float__", () => { calls.Add("left"); return 0.25; });
            var right = Protocol("__index__", () => { calls.Add("right"); return -1L; });
            Assert.Equal(Float(name, 0.25, -1L), Float(name, left, right));
            Assert.Equal(new[] { "left", "right" }, calls);
            calls.Clear();
            var bad = Protocol("__float__", () => { calls.Add("bad"); return 1L; });
            Assert.Throws<PyTypeError>(() => Call(name, bad, right));
            Assert.Equal(new[] { "bad" }, calls);
            calls.Clear();
            Assert.Throws<PyTypeError>(() => Call(name, left, bad));
            Assert.Equal(new[] { "left", "bad" }, calls);
        }
    }

    [Fact]
    public void RealBadFloatUsesActualOrdinaryAsciiReceiverAndResultTypeNames()
    {
        const string longReceiver = "VeryLongReceiverTypeNameThatExceedsFiftyAsciiCharactersForExactCPythonDiagnostic";
        const string longResult = "VeryLongReturnedTypeNameThatExceedsFiftyAsciiCharactersForExactCPythonDiagnostic";
        var result = OrdinaryDiagnosticClass(longResult).Invoke([], [], []);
        var named = OrdinaryDiagnosticClass(longReceiver, "__float__", () => result).Invoke([], [], []);
        Assert.Equal(longReceiver[..50] + ".__float__ returned non-float (type " + longResult[..50] + ")",
            Assert.Throws<PyTypeError>(() => Call("sqrt", named)).PyMessage);

        int calls = 0;
        var @base = OrdinaryDiagnosticClass("BaseFloat", "__float__", () => { calls++; return 4L; });
        var derived = OrdinaryDiagnosticClass("DerivedFloat", baseClass: @base).Invoke([], [], []);
        foreach (string api in new[] { "sqrt", "sin", "log", "floor", "ceil", "fabs" })
            Assert.Equal("DerivedFloat.__float__ returned non-float (type int)",
                Assert.Throws<PyTypeError>(() => Call(api, derived)).PyMessage);
        Assert.Equal(6, calls);
        var user = OrdinaryDiagnosticClass("UserResult").Invoke([], [], []);
        foreach (var (value, typeName) in new (object?, string)[]
        {
            (true, "bool"), (PyNone.Instance, "NoneType"), ("bad", "str"), (user, "UserResult"),
        })
        {
            var receiver = OrdinaryDiagnosticClass("BaseFloat", "__float__", () => value).Invoke([], [], []);
            Assert.Equal("BaseFloat.__float__ returned non-float (type " + typeName + ")",
                Assert.Throws<PyTypeError>(() => Call("sqrt", receiver)).PyMessage);
        }
    }

    [Fact]
    public void RealDiagnosticDoesNotAlterCallsThrownErrorsOrHeldNames()
    {
        int calls = 0;
        var valid = OrdinaryDiagnosticClass("Valid", "__float__", () => { calls++; return 4.0; }).Invoke([], [], []);
        Assert.Equal(2.0, Float("sqrt", valid));
        Assert.Equal(1, calls);
        var sentinel = new PyTypeError("from __float__");
        var raised = OrdinaryDiagnosticClass("Raised", "__float__", () => throw sentinel).Invoke([], [], []);
        Assert.Same(sentinel, Assert.Throws<PyTypeError>(() => Call("sqrt", raised)));
        var index = OrdinaryDiagnosticClass("BadIndex", "__index__", () => 4.0).Invoke([], [], []);
        Assert.Equal("__index__ returned non-int (type float)",
            Assert.Throws<PyTypeError>(() => Call("sqrt", index)).PyMessage);
        var unicodeReceiver = OrdinaryDiagnosticClass("名字", "__float__", () => 4L).Invoke([], [], []);
        Assert.Equal("__float__ returned non-float (type int)",
            Assert.Throws<PyTypeError>(() => Call("sqrt", unicodeReceiver)).PyMessage);
        var unicodeResult = OrdinaryDiagnosticClass("名字").Invoke([], [], []);
        var receiver = OrdinaryDiagnosticClass("Ascii", "__float__", () => unicodeResult).Invoke([], [], []);
        Assert.Equal("__float__ returned non-float (type 名字)",
            Assert.Throws<PyTypeError>(() => Call("sqrt", receiver)).PyMessage);
        // CLR 直接创建且未完成普通类终结的对象继续使用旧诊断。
        var unfinalized = Protocol("__float__", () => 4L);
        Assert.Equal("__float__ returned non-float (type int)",
            Assert.Throws<PyTypeError>(() => Call("sqrt", unfinalized)).PyMessage);

        var order = new List<string>();
        var left = OrdinaryDiagnosticClass("Left", "__float__", () => { order.Add("left"); return 4L; }).Invoke([], [], []);
        var right = OrdinaryDiagnosticClass("Right", "__float__", () => { order.Add("right"); return 2.0; }).Invoke([], [], []);
        Assert.Equal("Left.__float__ returned non-float (type int)",
            Assert.Throws<PyTypeError>(() => Call("pow", left, right)).PyMessage);
        Assert.Equal(new[] { "left" }, order);
    }

    private static PyClass OrdinaryDiagnosticClass(string name, string? protocol = null,
        Func<object?>? callback = null, PyClass? baseClass = null)
    {
        var cls = (PyClass)PyOps.MakeClass(name, baseClass is null ? [] : [baseClass], null);
        if (protocol is not null && callback is not null)
            cls.SetAttr(protocol, new PyFunction(protocol, PySignature.Create(protocol, ["self"], ["pos"], ["0"]),
                (_, _, _, _) => callback(), []));
        cls.FinalizeOrdinaryConstruction();
        return cls;
    }

    [Fact]
    public void IeeeResidualsHaveExactTieSubnormalAndSignedZeroResults()
    {
        double tiny = double.Epsilon, largest = double.MaxValue;
        foreach (var (x, y, remainder, fmod) in new (double, double, double, double)[]
        {
            (1.0, 2.0, 1.0, 1.0),
            (3.0, 2.0, -1.0, 1.0),
            (5.0, 2.0, 1.0, 1.0),
            (7.0, 2.0, -1.0, 1.0),
            (-3.0, -2.0, 1.0, -1.0),
            (0.9999999999999999, 2.0, 0.9999999999999999, 0.9999999999999999),
            (1.0000000000000002, 2.0, -0.9999999999999998, 1.0000000000000002),
            (3*tiny, 2*tiny, -tiny, tiny),
            (-3*tiny, 2*tiny, tiny, -tiny),
            (2*tiny, 3*tiny, -tiny, 2*tiny),
            (largest, 3*tiny, -tiny, 2*tiny),
            (largest, 3.0, -1.0, 2.0),
            (largest, 0.1, -0.04999999999999996, 0.050000000000000044),
            (9007199254740992.0, 3.0, -1.0, 2.0),
            (-largest, tiny, -0.0, -0.0),
            (-4.0, -2.0, -0.0, -0.0),
            (-0.0, double.PositiveInfinity, -0.0, -0.0),
            (3.0, double.NegativeInfinity, 3.0, 3.0),
        })
        {
            Assert.Equal(BitConverter.DoubleToInt64Bits(remainder),
                BitConverter.DoubleToInt64Bits(Float("remainder", x, y)));
            Assert.Equal(BitConverter.DoubleToInt64Bits(fmod),
                BitConverter.DoubleToInt64Bits(Float("fmod", x, y)));
        }
        foreach (string api in new[] { "remainder", "fmod" })
        {
            foreach (var (x, y) in new (double, double)[]
            {
                (1.0, 0.0), (1.0, -0.0), (0.0, 0.0),
                (double.PositiveInfinity, 1.0), (double.NegativeInfinity, double.PositiveInfinity),
            })
                Assert.Equal("math domain error", Assert.Throws<PyValueError>(() => Call(api, x, y)).PyMessage);
            Assert.True(double.IsNaN(Float(api, double.NaN, 0.0)));
            Assert.True(double.IsNaN(Float(api, double.PositiveInfinity, double.NaN)));
            Assert.True(double.IsNaN(Float(api, double.NaN, double.PositiveInfinity)));
        }
    }

    [Fact]
    public void HypotScalesExtremeAndSubnormalValuesAndKeepsSpecialCases()
    {
        double tiny = double.Epsilon;
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("hypot")));
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("hypot", -0.0)));
        Assert.Equal(0L, BitConverter.DoubleToInt64Bits(Float("hypot", -0.0, 0.0)));
        Assert.Equal(3.0, Float("hypot", -3.0));
        Assert.Equal(5.0, Float("hypot", 3.0, 4.0));
        Assert.Equal(13.0, Float("hypot", 3L, 4L, 12L));
        Assert.Equal(tiny, Float("hypot", tiny, tiny));
        Assert.Equal(2*tiny, Float("hypot", tiny, tiny, tiny));
        Assert.Equal(5*tiny, Float("hypot", 3*tiny, 4*tiny));
        Assert.Equal(double.MaxValue, Float("hypot", double.MaxValue, tiny));
        Assert.Equal(double.PositiveInfinity, Float("hypot", double.MaxValue, double.MaxValue));
        Assert.Equal(double.PositiveInfinity, Float("hypot", double.NaN, double.NegativeInfinity));
        Assert.Equal(double.PositiveInfinity, Float("hypot", double.PositiveInfinity, double.NaN, 1.0));
        Assert.True(double.IsNaN(Float("hypot", double.NaN, 1.0)));
        foreach (var (expected, args) in new (double, object?[])[]
        {
            (0.7681145747868607, [0.1, -0.3, 0.7]),
            (5e-300, [3e-300, 4e-300]),
            (5e300, [3e300, 4e300]),
            (1.4142135623730951e308, [1e308, 1e308]),
            (1.0000000000000002, [1.0, 1e-8, 1e-8, 1e-8, 1e-8]),
            (42.24926034855522, [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0]),
        })
        {
            double actual = Float("hypot", args);
            double ulp = Math.Max(Math.Abs(Math.BitIncrement(expected) - expected),
                Math.Abs(Math.BitDecrement(expected) - expected));
            Assert.InRange(Math.Abs(actual - expected), 0, 2 * ulp);
        }
        object?[] many = new object?[32];
        Array.Fill(many, 1.0);
        Assert.Equal(5.656854249492381, Float("hypot", many));
    }

    [Fact]
    public void ResidualAndNormRealCallbacksAndArityRemainOrdered()
    {
        foreach (string name in new[] { "remainder", "fmod", "hypot" })
        {
            var events = new List<string>();
            var left = Protocol("__float__", () => { events.Add("left"); return 3.0; });
            var right = Protocol("__index__", () => { events.Add("right"); return 2L; });
            Assert.Equal(Float(name, 3.0, 2L), Float(name, left, right));
            Assert.Equal(new[] { "left", "right" }, events);
            events.Clear();
            var bad = OrdinaryDiagnosticClass("BadFloat", "__float__", () => { events.Add("bad"); return 3L; }).Invoke([], [], []);
            Assert.Equal("BadFloat.__float__ returned non-float (type int)",
                Assert.Throws<PyTypeError>(() => Call(name, bad, right)).PyMessage);
            Assert.Equal(new[] { "bad" }, events);
            events.Clear();
            var sentinel = new PyTypeError("callback sentinel");
            var raised = Protocol("__float__", () => { events.Add("raised"); throw sentinel; });
            Assert.Same(sentinel, Assert.Throws<PyTypeError>(() => Call(name, double.PositiveInfinity, raised)));
            Assert.Equal(new[] { "raised" }, events);
            events.Clear();
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(Attributes[name], [left], ["y"], [2L]));
            Assert.Empty(events);
        }
        var order = new List<string>();
        var later = Protocol("__float__", () => { order.Add("later"); return 2.0; });
        Assert.Equal(double.PositiveInfinity, Float("hypot", double.NaN, double.PositiveInfinity, later));
        Assert.Equal(new[] { "later" }, order);
        Assert.Throws<PyTypeError>(() => Call("hypot", new PyTuple([3L, 4L])));
        Assert.Throws<PyOverflowError>(() => Call("hypot", double.PositiveInfinity, BigInteger.Pow(10, 400)));
    }

    internal static object Protocol(string name, Func<object?> body)
    {
        var cls = (PyClass)PyOps.MakeClass("Number", [], null);
        cls.SetAttr(name, new PyFunction(name, PySignature.Create(name, ["self"], ["pos"], ["0"]),
            (_, _, _, _) => body(), []));
        return cls.Invoke([], [], [])!;
    }
}

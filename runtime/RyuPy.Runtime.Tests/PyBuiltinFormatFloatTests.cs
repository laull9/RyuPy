// 显式g/G有限数值域：既有CP参考加边界候选；真正CP-driver验证由父任务唯一执行。
using System;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyBuiltinFormatFloatTests
{
    private static string Format(double value, string spec) =>
        Assert.IsType<string>(PyOps.CallBuiltin("format", [value, spec], [], []));

    [Theory]
    [InlineData(1.0, "g", "1")]
    [InlineData(1.23456789, "g", "1.23457")]
    [InlineData(1.23456789, ".0g", "1")]
    [InlineData(0.0001, "g", "0.0001")]
    [InlineData(0.00001, "g", "1e-05")]
    [InlineData(999999.5, "g", "1e+06")]
    [InlineData(999999.5, "G", "1E+06")]
    [InlineData(1.25, ".2g", "1.2")]
    [InlineData(1.75, ".2g", "1.8")]
    [InlineData(2.5, ".1g", "2")]
    [InlineData(3.5, ".1g", "4")]
    [InlineData(-1.25, ".2g", "-1.2")]
    [InlineData(-0.0, "g", "-0")]
    [InlineData(-0.0, "+010g", "-000000000")]
    public void DefaultPrecisionRoundingAndScientificThreshold(double value, string spec, string expected) =>
        Assert.Equal(expected, Format(value, spec));

    [Fact]
    public void ExtremesUseTheGeneralBackendWithoutFloatReprFallback()
    {
        Assert.Equal("1.79769e+308", Format(double.MaxValue, "g"));
        Assert.Equal("4.94066e-324", Format(double.Epsilon, "g"));
        Assert.Equal("2.22507e-308", Format(BitConverter.Int64BitsToDouble(0x0010000000000000), "g"));
        Assert.Equal("0.10000000000000001", Format(0.1, ".17g"));
        Assert.Equal("0.100000000000000006", Format(0.1, ".18g"));
        Assert.Equal("0.1000000000000000055511151231257827021181583404541", Format(0.1, ".50g"));
        Assert.Equal("0.1000000000000000055511151231257827021181583404541015625", Format(0.1, ".100g"));
    }

    [Fact]
    public void SpecialValuesUsePythonTextAndIgnoreNaNSignBit()
    {
        Assert.Equal("inf", Format(double.PositiveInfinity, "g"));
        Assert.Equal("-INF", Format(double.NegativeInfinity, "G"));
        Assert.Equal("+000000inf", Format(double.PositiveInfinity, "+010g"));
        Assert.Equal("-000000inf", Format(double.NegativeInfinity, "+010g"));
        foreach (double value in new[] { BitConverter.Int64BitsToDouble(0x7ff8000000000000L),
            BitConverter.Int64BitsToDouble(unchecked((long)0xfff8000000000000UL)) })
        {
            Assert.Equal("nan", Format(value, "g")); Assert.Equal("NAN", Format(value, "G"));
            Assert.Equal("+000000nan", Format(value, "+010g"));
            Assert.Equal(" NAN", Format(value, " G"));
        }
    }

    [Theory]
    [InlineData(1.25, "*=+10g", "+*****1.25")]
    [InlineData(1.25, "*<010g", "1.25******")]
    [InlineData(1.25, "^9g", "  1.25   ")]
    [InlineData(1.25, "😀^7g", "😀1.25😀😀")]
    [InlineData(-1.25, "010g", "-000001.25")]
    public void NumericPaddingRespectsExplicitFillAndCodepointWidth(double value, string spec, string expected) =>
        Assert.Equal(expected, Format(value, spec));

    [Fact]
    public void UnsupportedAndInvalidDomainsRemainDistinctForFiniteAndSpecialValues()
    {
        foreach (double value in new[] { 1.0, double.NaN, double.PositiveInfinity })
        {
            foreach (string spec in new[] { "e", "%", ".2", ">10", "#g", "zg", ",g", "_g", "n", "#f", "zF", ",f", "_F" })
                Assert.Throws<PyNotImplementedError>(() => Format(value, spec));
            foreach (string spec in new[] { "x", "s", ",n" })
                Assert.Throws<PyValueError>(() => Format(value, spec));
            Assert.Equal("precision too big", Assert.Throws<PyValueError>(() => Format(value, ".2147483648g")).Message);
        }
        // finite只测真实后端guard；特殊数不调用后端，大precision仍安全输出短字符串。
        Assert.Throws<PyNotImplementedError>(() => Format(1.0, ".1000000000g"));
        Assert.Equal("nan", Format(double.NaN, ".1000000000g"));
        Assert.Equal("+000000NAN", Format(double.NaN, "+010.2147483647G"));
        Assert.Equal("inf", Format(double.PositiveInfinity, ".1000000000g"));
        Assert.Equal("-000000INF", Format(double.NegativeInfinity, "+010.2147483647G"));
        Assert.Equal("0", Format(0.0, ".1000000000g"));
        Assert.Equal("-000000000", Format(-0.0, "+010.2147483647G"));
        Assert.Throws<PyNotImplementedError>(() => Format(1.0, "😀>536870897g"));
    }

    [Theory]
    [InlineData(1.25, "f", "1.250000")]
    [InlineData(1.25, ".1f", "1.2")]
    [InlineData(1.75, ".1F", "1.8")]
    [InlineData(2.5, ".0f", "2")]
    [InlineData(3.5, ".0F", "4")]
    [InlineData(2.675, ".2f", "2.67")]
    [InlineData(9.999995, ".2f", "10.00")]
    [InlineData(-0.0, "f", "-0.000000")]
    [InlineData(-0.0001, "+08.2F", "-0000.00")]
    [InlineData(1.25, "*^8.2f", "**1.25**")]
    [InlineData(1.25, "😀^7.2F", "😀1.25😀😀")]
    public void FixedPrecisionUsesFractionalDigitsAndExactSignAndFill(double value, string spec, string expected) =>
        Assert.Equal(expected, Format(value, spec));

    [Fact]
    public void FixedExtremesRetainTheActualBinaryValueAndSpecialText()
    {
        Assert.Equal("\ud8001.25\ud800\ud800", Format(1.25, "\ud800^7.2f"));
        Assert.Equal("0." + new string('0', 323) + "5", Format(double.Epsilon, ".324f"));
        Assert.Equal("-0." + new string('0', 323) + "5", Format(-double.Epsilon, ".324F"));
        Assert.Equal(new System.Numerics.BigInteger(double.MaxValue).ToString(System.Globalization.CultureInfo.InvariantCulture), Format(double.MaxValue, ".0f"));
        Assert.Equal("0." + new string('0', 50), Format(0.0, ".50f"));
        Assert.Equal("0.10000000149011612", PyOps.CallBuiltin("format", [0.1f, ".17f"], [], []));
        Assert.Equal("+000000INF", Format(double.PositiveInfinity, "+010.4F"));
        Assert.Equal("-inf", Format(double.NegativeInfinity, ".4f"));
        double negativeNaN = BitConverter.Int64BitsToDouble(unchecked((long)0xfff8000000000000UL));
        Assert.Equal(" NAN", Format(negativeNaN, " .2F"));
        Assert.Equal("nan", Format(negativeNaN, "f"));
    }

    [Fact]
    public void FixedParserErrorsStillPrecedeThePresentation()
    {
        foreach (double value in new[] { 0.0, 1.0, double.NaN, double.PositiveInfinity })
        {
            Assert.Equal("precision too big", Assert.Throws<PyValueError>(() => Format(value, ".2147483648f")).Message);
            Assert.Throws<PyValueError>(() => Format(value, ".f"));
            Assert.Throws<PyValueError>(() => Format(value, "1.2fX"));
        }
    }
}

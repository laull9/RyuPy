// Exact-product test-only current-thread allocation for the existing f-string numeric path.
using System;
using System.Globalization;
using System.Numerics;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class NumericPaddingBaselineTests
{
    private readonly ITestOutputHelper output;
    public NumericPaddingBaselineTests(ITestOutputHelper output) => this.output = output;

    private static string ReferencePadding(string sign, string body, char fill, char align, bool zero, int width)
    {
        int pad = Math.Max(0, width - sign.Length - body.Length);
        if (pad == 0) return sign + body;
        if (align == '<') return sign + body + new string(fill, pad);
        if (align == '^') return new string(fill, pad / 2) + sign + body + new string(fill, pad - pad / 2);
        if (align == '=' || zero) return sign + new string(fill, pad) + body;
        return new string(fill, pad) + sign + body;
    }

    [Fact]
    public void MeasureActualFormatValueWithRetainedOutput()
    {
        const int warm = 128, calls = 512, rounds = 3;
        object value = -42L;
        foreach (int width in new[] { 1, 8, 80, 4096 })
        {
            foreach (char align in new[] { '<', '>', '^', '=', 'z' })
            {
                bool zero = align == 'z';
                string widthText = width.ToString(CultureInfo.InvariantCulture);
                string spec = zero ? "0" + widthText + "d" : "*" + align + widthText + "d";
                string expected = ReferencePadding("-", "42", zero ? '0' : '*', align, zero, width);
                string held = PyOps.FormatValue(value, spec, 0);
                Assert.Equal(expected, held);
                string another = PyOps.FormatValue(value, spec, 0);
                Assert.Equal(expected, another);
                if (width > 3) Assert.NotSame(held, another);
                string last = held;
                for (int i = 0; i < warm; i++) last = PyOps.FormatValue(value, spec, 0);
                GC.KeepAlive(last);
                for (int r = 0; r < rounds; r++)
                {
                    int thread = Environment.CurrentManagedThreadId;
                    int matched = 0;
                    long before = GC.GetAllocatedBytesForCurrentThread();
                    for (int i = 0; i < calls; i++)
                    {
                        last = PyOps.FormatValue(value, spec, 0);
                        if (last == expected) matched++;
                    }
                    long amount = GC.GetAllocatedBytesForCurrentThread() - before;
                    Assert.Equal(thread, Environment.CurrentManagedThreadId);
                    Assert.Equal(calls, matched);
                    Assert.True(amount >= 0);
                    Assert.Equal(expected, held);
                    Assert.Equal(expected, last);
                    Assert.Equal(Math.Max(3, width), last.Length);
                    if (width > 3) Assert.NotSame(held, last);
                    GC.KeepAlive(held); GC.KeepAlive(last);
                    output.WriteLine($"PADDING_BASELINE {(zero ? "zero" : ((int)align).ToString(CultureInfo.InvariantCulture))}-{width} warm={warm} calls={calls} round={r} bytes={amount} bytes_per_call={amount / (double)calls:R} length={last.Length}");
                }
            }
        }
    }

    [Fact]
    public void IntegerPrefixSignsGroupingAndWidthRetainRawCharacters()
    {
        var rows = new (object Value, string Spec, string Expected)[]
        {
            (42L, "+08d", "+0000042"),
            (-42L, "#012x", "-00000000x2a"),
            (42L, "#12X", "        0X2A"),
            (42L, "#012x", "000000000x2a"),
            (-42L, "*^8d", "**-42***"),
            (-42L, "*>8d", "*****-42"),
            (-42L, "*<8d", "-42*****"),
            (-42L, "*=8d", "-*****42"),
            (42L, " > 8d", "      42"),
            (1234L, "08,d", "0001,234"),
            (long.MinValue, ">22d", "  -9223372036854775808"),
            (BigInteger.Parse("123456789012345678901234567890", CultureInfo.InvariantCulture), "*^32d", "*123456789012345678901234567890*"),
            (65L, "*^8c", "***A****"),
            (128512L, ">8c", "      " + char.ConvertFromUtf32(128512)),
        };
        foreach (var row in rows) Assert.Equal(row.Expected, PyOps.FormatValue(row.Value, row.Spec, 0));
    }

    [Fact]
    public void FloatAndTextPathsAndUtf16PadsRemainSeparate()
    {
        Assert.Equal("-***1.25", PyOps.FormatValue(-1.25, "*=8.2f", 0));
        Assert.Equal("000-0.00", PyOps.FormatValue(-0.0, "0>8.2f", 0)); // explicit fill, no parsed Zero flag
        Assert.Equal("  1.25e+00", PyOps.FormatValue(1.25, ">10.2e", 0));
        Assert.Equal("*12.5%**", PyOps.FormatValue(0.125, "*^8.1%", 0));
        Assert.Equal("     nan", PyOps.FormatValue(double.NaN, ">8.2f", 0));
        Assert.Equal("    -inf", PyOps.FormatValue(double.NegativeInfinity, ">8.2f", 0));
        Assert.Equal("00000inf", PyOps.FormatValue(double.PositiveInfinity, "08.2f", 0));
        foreach (char fill in new[] { '雪', '\ud83d', '\ude00' })
        {
            foreach (char align in new[] { '<', '>', '^', '=' })
            {
                string spec = string.Concat(fill, align, "8d");
                string expected = ReferencePadding("-", "12", fill, align, false, 8);
                string text = PyOps.FormatValue(-12L, spec, 0);
                Assert.Equal(8, text.Length);
                Assert.Equal(expected.ToCharArray(), text.ToCharArray());
            }
        }
        string raw = new string(new[] { 'a', 'b', 'c' });
        Assert.Same(raw, PyOps.FormatValue(raw, "1s", 0));
        Assert.Equal("***abc", PyOps.FormatValue(raw, "*>6s", 0));
        Assert.Equal("Unknown format code 'q' for object of type 'int'",
            Assert.Throws<PyValueError>(() => PyOps.FormatValue(42L, "q", 0)).Message);
        Assert.Equal("Invalid format specifier '8.' for object of type 'int'",
            Assert.Throws<PyValueError>(() => PyOps.FormatValue(42L, "8.", 0)).Message);
    }
}

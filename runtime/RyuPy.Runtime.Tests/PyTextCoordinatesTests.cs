// 字符串与正则共享的恒等映射合同：完整扫描证明、端点、跨 SIMD 边界和代理项旁表。
namespace RyuPy.Runtime.Tests;

public sealed class PyTextCoordinatesTests
{
    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(7)]
    [InlineData(15)]
    [InlineData(16)]
    [InlineData(31)]
    [InlineData(32)]
    [InlineData(255)]
    [InlineData(2048)]
    public void CoordinateProofCoversEveryRequestedUnit(int prefix)
    {
        string start = new('汉', prefix);
        string plain = start + "\0e\u0301\ud7ff\ue000\uffff";
        Assert.True(PyText.IsUnitIndexed(plain));
        var map = new PyRegexText(plain);
        Assert.Equal(plain.Length, map.Length);
        Assert.Equal("\0", PyText.At(plain, prefix));
        Assert.Equal(plain.Length, map.Offsets[plain.Length]);
        Assert.Equal(plain.Length, map.Point(plain.Length));
        Assert.Throws<PyRuntimeError>(() => map.Point(-1));
        Assert.Throws<PyRuntimeError>(() => map.Point(plain.Length + 1));
        Assert.Throws<IndexOutOfRangeException>(() => map.Offsets[plain.Length + 1]);

        foreach (string tail in new[] { "\ud800", "\udfff", "😀" })
        {
            string value = start + tail + "\0X";
            Assert.False(PyText.IsUnitIndexed(value));
            Assert.Equal(tail, PyText.At(value, prefix));
            Assert.Equal(tail, PyText.At(value, -3));
            Assert.Equal("\0", PyText.At(value, prefix + 1));
            Assert.Equal(prefix + tail.Length, PyText.OffsetOf(value, prefix + 1));
            Assert.Equal(prefix + 3L, PyText.Length(value));
            var slow = new PyRegexText(value);
            Assert.Equal(prefix + 1, slow.Point(prefix + tail.Length));
            Assert.Equal(prefix + tail.Length, slow.Offsets[prefix + 1]);
            if (tail.Length == 2) Assert.Throws<PyRuntimeError>(() => slow.Point(prefix + 1));
            Assert.Throws<PyIndexError>(() => PyText.At(value, prefix + 3));
            Assert.Throws<PyIndexError>(() => PyText.At(value, long.MinValue));
            Assert.Throws<PyIndexError>(() => PyText.At(value, long.MaxValue));
        }
    }

    [Fact]
    public void EqualUtf16DoesNotCollapseSeparateSurrogateCodePoints()
    {
        string together = "😀";
        string split = PyUnicodePoints.Concat("\ud83d", "\ude00");
        Assert.Equal(together, split);
        Assert.False(PyText.IsUnitIndexed(split));
        Assert.False(PyText.IsUnitIndexed(together));
        Assert.Equal(1L, PyText.Length(together));
        Assert.Equal(2L, PyText.Length(split));
        Assert.Equal("\ud83d", PyText.At(split, 0));
        Assert.Equal("\ude00", PyText.At(split, 1));
        Assert.Equal("\ude00", PyText.Slice(split, new PySlice(1L, null, null)));
        Assert.Equal(together, PyText.At(together, 0));
        Assert.Throws<PyIndexError>(() => PyText.At(together, 1));
    }

    [Fact]
    public void EncodedCodePointsAreDecodedBeforeProjection()
    {
        // 双 16 位单位的中性格式：U+0000、两个独立代理、真实 U+1F600、尾 NUL。
        const string encoded = "\0\0\0\ud83d\0\ude00\u0001\uf600\0\0";
        string value = PyUnicodePoints.Literal(encoded);
        Assert.Equal(encoded, PyUnicodePoints.Points(value));
        Assert.True(PyUnicodePoints.Has(value));
        Assert.False(PyText.IsUnitIndexed(value));
        Assert.Equal(5L, PyText.Length(value));
        Assert.Equal("\0", PyText.At(value, 0));
        Assert.Equal("\ud83d", PyText.At(value, 1));
        Assert.Equal("\ude00", PyText.At(value, 2));
        Assert.Equal("😀", PyText.At(value, 3));
        Assert.Equal("\0", PyText.At(value, -1));
        Assert.Equal("\0\ud83d\0\ude00", PyUnicodePoints.Points(PyText.Slice(value, new PySlice(1L, 3L, null))));
        string ordinary = PyUnicodePoints.Literal("\0\0\0汉\0\0");
        Assert.True(PyText.IsUnitIndexed(ordinary));
        Assert.Equal(3L, PyText.Length(ordinary));
        var map = new PyRegexText(ordinary);
        Assert.Equal(1, map.Point(1));
        // 显式双臂测试同时验证开关确实作用于运行时而非仅改变构建目录。
        if (bool.TryParse(Environment.GetEnvironmentVariable("RYUPY_COORDINATES_EXPECTED"), out bool enabled))
            Assert.Equal(enabled, ReferenceEquals(map.Offsets, map));
    }

    [Theory]
    [InlineData("a汉\0e\u0301")]
    [InlineData("a😀\0e\u0301")]
    public void RegionSpansAndEmptyRetryUseCodePointPositions(string text)
    {
        var match = Assert.IsType<PyRegexMatch>(PyRegex.Compile(".").Apply("match", text, 1, 2));
        Assert.Equal(1L, match.GetAttr("pos"));
        Assert.Equal(2L, match.GetAttr("endpos"));
        Assert.Equal(PyText.At(text, 1), match.Group(0));
        var empty = PyRegex.Compile(".*?");
        var results = Assert.IsType<PyList>(empty.Apply("findall", text, 1, 2));
        Assert.Equal(new[] { "", PyText.At(text, 1), "" }, results.Items.Cast<string>().ToArray());
        Assert.Equal(new string('-', 11), empty.Substitute("-", text, 0, false));
    }
}

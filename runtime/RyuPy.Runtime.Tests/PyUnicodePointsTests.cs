// 精确代理码点边界与CLR intern隔离；测试真实Runtime通用入口而非复制实现。
using RyuPy.Runtime;
namespace RyuPy.Runtime.Tests;
public sealed class PyUnicodePointsTests
{
    [Fact]
    public void ExplicitPairsNeverPolluteInternedEmoji()
    {
        string emoji = "😀";
        string pair = PyOps.UnicodeFromCodePoints("\0\ud83d\0\ude00");
        Assert.False(ReferenceEquals(pair, emoji));
        Assert.Equal(2, PyText.Length(pair));
        Assert.Equal(1, PyText.Length(emoji));
        Assert.False(PyHash.Equal(pair, emoji));
        Assert.Equal("'\\ud83d\\ude00'", PyRepr.Quote(pair));
        Assert.Equal("'😀'", PyRepr.Quote(emoji));
        var dict = new PyDict(); dict.Set(pair, 1L); dict.Set(emoji, 2L);
        Assert.Equal(2, dict.Count);
    }
    [Fact]
    public void ConcatSliceRepeatAndJoinRetainBoundaries()
    {
        string pair = Builtins.StrConcat("\ud83d", "\ude00");
        Assert.Equal(2, PyText.Length(pair));
        Assert.Equal(0xd83d, PyText.At(pair, 0)[0]);
        Assert.Equal(4, PyText.Length(PyUnicodePoints.Repeat(pair, 2)));
        Assert.Equal(2, PyText.Length(PyUnicodePoints.Join("", ["\ud83d", "\ude00"])));
        Assert.Throws<PyUnicodeEncodeError>(() => PyEncoding.Encode(pair, "utf-8"));
        Assert.Equal(new byte[] {240,159,152,128}, PyEncoding.Encode("😀", "utf-8"));
    }
    [Fact]
    public void OrdinaryRepeatOwnsItsResultAndPreservesCodepointBoundaries()
    {
        string source = new string("a界😀".AsSpan());
        string result = PyUnicodePoints.Repeat(source, 5);
        Assert.Same(string.Empty, PyUnicodePoints.Repeat(source, 0));
        Assert.Same(source, PyUnicodePoints.Repeat(source, 1));
        Assert.NotSame(source, result);
        Assert.NotSame(result, PyUnicodePoints.Repeat(source, 5));
        Assert.Equal("a界😀a界😀a界😀a界😀a界😀", result);
        Assert.Equal(15, PyText.Length(result));
        Assert.False(PyUnicodePoints.Has(result));
        // 真实跨次相邻代理和已经带旁表的源仍走原路径，不把它们误作一个补充码点。
        string boundary = "\ude00x\ud83d";
        string repeated = PyUnicodePoints.Repeat(boundary, 3);
        Assert.True(PyUnicodePoints.Has(repeated));
        Assert.Equal(9, PyText.Length(repeated));
        Assert.Equal(PyUnicodePoints.Points(boundary) + PyUnicodePoints.Points(boundary) + PyUnicodePoints.Points(boundary),
            PyUnicodePoints.Points(repeated));
        string split = Builtins.StrConcat("\ud83d", "\ude00");
        Assert.True(PyUnicodePoints.Has(PyUnicodePoints.Repeat(split, 3)));
        Assert.Equal(6, PyText.Length(PyUnicodePoints.Repeat(split, 3)));
    }

    [Fact]
    public void MalformedNeutralInputHasPythonErrors()
    {
        Assert.Throws<PyValueError>(() => PyOps.UnicodeFromCodePoints("x"));
        Assert.Throws<PyValueError>(() => PyOps.UnicodeFromCodePoints("\u0011\0"));
    }

    [Fact]
    public void ExactStringComparisonPreservesCodePointsAndBooleanIdentity()
    {
        // 两个高低代理分别作为码点，不等于单个表情；两个独立构造的代理序列相等。
        string pair = PyOps.UnicodeFromCodePoints("\0\ud83d\0\ude00");
        string copy = Builtins.StrConcat("\ud83d", "\ude00");
        Assert.NotSame(pair, copy);
        string[] values = ["", "\0", "a", "a\0", "a\0b", "中", "\ud83d", pair, "\ude00", "\ue000", "😀"];
        int[] ops = [PyOps.Eq, PyOps.Ne, PyOps.Lt, PyOps.Le, PyOps.Gt, PyOps.Ge];
        for (int i = 0; i < values.Length; i++)
            for (int j = 0; j < values.Length; j++)
            {
                bool[] expected = [i == j, i != j, i < j, i <= j, i > j, i >= j];
                for (int k = 0; k < ops.Length; k++)
                {
                    Assert.Equal(expected[k], PyOps.Compare(ops[k], values[i], values[j]));
                    Assert.Same(PyOps.BoxBool(expected[k]), PyOps.CompareValue(ops[k], values[i], values[j]));
                }
            }
        Assert.Same(PyOps.TrueObject, PyOps.CompareValue(PyOps.Eq, pair, copy));
        Assert.False(PyOps.Compare(PyOps.Ne, pair, copy));
        Assert.Throws<PyRuntimeError>(() => PyOps.Compare(9999, pair, copy));
        Assert.Throws<PyRuntimeError>(() => PyOps.CompareValue(9999, "x", "x"));
    }

    [Fact]
    public void MixedStringComparisonKeepsReflectedRawResult()
    {
        var cls = new PyClass("Comparison");
        var marker = new PyList([42L]);
        int calls = 0;
        cls.Attributes["__eq__"] = PyNativeFunctions.Create("__eq__", ["self", "other"], [null, null], 2,
            args => { calls++; Assert.Equal("buy", args[1]); return marker; });
        var instance = new PyInstance(cls);
        Assert.Same(marker, PyOps.CompareValue(PyOps.Eq, "buy", instance));
        Assert.Same(marker, PyOps.CompareValue(PyOps.Eq, instance, "buy"));
        Assert.True(PyOps.Compare(PyOps.Eq, "buy", instance));
        Assert.Equal(3, calls);
    }
}

using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

/// <summary>相等性与哈希规则的差分测试：期望值均以 CPython 3.12 的实际行为为准。</summary>
public class PyHashTests
{
    [Fact]
    public void StringHashPreservesSignedUtf16Recurrence()
    {
        // 对照优化前逐码元取余的算法，不与 CPython 随机化的哈希数值比较。
        static long Reference(string value)
        {
            long hash = 0;
            foreach (char ch in value)
                hash = unchecked(hash * 1000003 + ch) % ((1L << 61) - 1);
            return hash;
        }

        string[] boundaries =
        [
            "", "\0", "a\0", "\0a", "中\0文", "\ud800", "\udfff", "😀", "😀x",
            "\uffff", "\uffff\uffff", "\uffff\uffff\uffff", "\uffff\uffff\uffff\uffff",
            new('界', 31), new('界', 32), new('界', 33),
        ];
        foreach (string value in boundaries)
        {
            Assert.Equal(Reference(value), PyHash.Of(value));
            Assert.Equal(Reference(value), PyHash.Of(value)); // 同时覆盖长键缓存
        }

        var random = new Random(12345);
        var units = new char[5];
        for (int sample = 0; sample < 4096; sample++)
        {
            for (int i = 0; i < units.Length; i++)
                units[i] = (char)random.Next(65536);
            for (int length = 1; length <= units.Length; length++)
            {
                string value = new(units, 0, length);
                Assert.Equal(Reference(value), PyHash.Of(value));
            }
        }
    }

    [Fact]
    public void ShortStringHashCollisionsKeepDistinctKeysAndFirstIdentity()
    {
        string key = new('a', 1);
        string equal = new('a', 1);
        Assert.NotSame(key, equal);
        Assert.Equal(PyHash.Of(key), PyHash.Of("\0a"));
        var dict = new PyDict();
        dict.Set(key, 1L);
        dict.Set("\0a", 2L);
        dict.Set(equal, 3L);
        Assert.Equal(2, dict.Count);
        Assert.Same(key, dict.Keys.First());
        Assert.Equal(3L, dict.Get(key));
        Assert.Equal(2L, dict.Get("\0a"));
    }

    [Fact]
    public void NanIsNeverEqualToItself()
    {
        object nan = double.NaN;
        Assert.False(PyHash.Equal(nan, nan));
        Assert.False(PyHash.Equal(double.NaN, 1.0));
    }

    [Fact]
    public void SequenceEqualityRecognizesSharedNanButNotDistinctNanObjects()
    {
        object shared = double.NaN;
        object distinct = double.NaN;
        Assert.False(PyHash.Equal(shared, shared));
        Assert.True(PyHash.Equal(new PyList([shared]), new PyList([shared])));
        Assert.True(PyHash.Equal(new PyTuple([shared]), new PyTuple([shared])));
        Assert.False(PyHash.Equal(new PyList([shared]), new PyList([distinct])));
        Assert.False(PyHash.Equal(new PyTuple([shared]), new PyTuple([distinct])));
    }

    [Fact]
    public void NanKeyIsFoundByIdentityInDict()
    {
        // 与 CPython 一致：d[nan] 能取回自己（字典查找带指针快判），但 nan == nan 仍为假
        var dict = new PyDict();
        object nan = double.NaN;
        dict.Set(nan, 1L);
        Assert.True(dict.Contains(nan));
        Assert.Equal(1L, dict.Get(nan));

        dict.Set(double.NaN, 2L);
        Assert.Equal(2L, dict.Count);
    }

    [Fact]
    public void IntFloatEqualityIsExactBeyondDoublePrecision()
    {
        var justPastDouble = BigInteger.Parse("9007199254740993");
        Assert.False(PyHash.Equal(justPastDouble, 9007199254740992.0));
        Assert.True(PyHash.Equal(BigInteger.Parse("9007199254740992"), 9007199254740992.0));
        Assert.True(PyHash.Equal(2L, 2.0));
        Assert.False(PyHash.Equal(0.5, 1L));
    }

    [Fact]
    public void TrueEqualsOneEqualsOnePointZero()
    {
        Assert.True(PyHash.Equal(true, 1L));
        Assert.True(PyHash.Equal(true, 1.0));
        Assert.Equal(PyHash.Of(true), PyHash.Of(1L));
        Assert.Equal(PyHash.Of(1L), PyHash.Of(1.0));
    }

    [Fact]
    public void ContainersCompareByContentAndHashOnlyWhenImmutable()
    {
        Assert.True(PyHash.Equal(new PyList([1L, 2L]), new PyList([1L, 2L])));
        Assert.True(PyHash.Equal(new PyTuple([1L, "a"]), new PyTuple([1L, "a"])));
        Assert.False(PyHash.Equal(new PyTuple([1L]), new PyList([1L])));

        Assert.Throws<PyTypeError>(() => PyHash.Of(new PyList()));
        Assert.Throws<PyTypeError>(() => PyHash.Of(new PyDict()));
        Assert.Throws<PyTypeError>(() => PyHash.Of(new PySet()));
    }
}

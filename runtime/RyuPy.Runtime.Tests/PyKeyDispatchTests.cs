// 键域判据合并：仅顶层精确键能跳过外来标量；递归回调、异常和身份规则不变。
using System;
using System.Collections.Generic;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyKeyDispatchTests
{
    private static readonly IEqualityComparer<object> Keys = PyKeyComparer.Instance;

    // 故意同时是 tuple 派生载体与外来标量，防止用 is PyTuple 替换精确根布局判断。
    private sealed class DerivedReader() : PyTuple([1L]), IPyForeignExactScalar
    {
        public bool Alive = true;
        public int Copies;

        public bool TryReadExactScalar(out object? value, out string? points, bool materialize = true)
        {
            if (!Alive) throw new ObjectDisposedException("provider");
            if (materialize) Copies++;
            value = materialize ? 17L : null;
            points = null;
            return true;
        }
    }

    [Fact]
    public void DerivedReaderRetainsTopLevelCanonicalizationAndLiveness()
    {
        var key = new DerivedReader();
        var tuple = new PyTuple([1L]);
        Assert.Equal(Keys.GetHashCode(17L), Keys.GetHashCode(key));
        Assert.True(Keys.Equals(key, 17L));
        Assert.True(Keys.Equals(17L, key));
        Assert.False(Keys.Equals(key, tuple));
        Assert.False(Keys.Equals(tuple, key));
        Assert.Equal(1, key.Copies);
        // 元组元素不是独立字典键，必须继续走原始的元素比较和哈希。
        var wrapped = new PyTuple([key]);
        Assert.False(Keys.Equals(wrapped, new PyTuple([17L])));
        Assert.Equal(Keys.GetHashCode(new PyTuple([tuple])), Keys.GetHashCode(wrapped));
        key.Alive = false;
        Assert.True(Keys.Equals(key, key));
        Assert.Throws<ObjectDisposedException>(() => Keys.GetHashCode(key));
        Assert.Throws<ObjectDisposedException>(() => Keys.Equals(key, 17L));
        Assert.Throws<ObjectDisposedException>(() => Keys.Equals(tuple, key));
    }

    [Fact]
    public void NestedNaNAndNumericAliasesKeepTheOriginalKey()
    {
        object nan = double.NaN;
        var first = new PyTuple([new PyTuple([nan, true])]);
        var equal = new PyTuple([new PyTuple([nan, 1.0])]);
        var other = new PyTuple([new PyTuple([double.NaN, 1L])]);
        Assert.True(Keys.Equals(first, equal));
        Assert.Equal(Keys.GetHashCode(first), Keys.GetHashCode(equal));
        Assert.False(Keys.Equals(first, other));
        var dict = new PyDict();
        dict.Set(first, 1L);
        dict.Set(equal, 2L);
        Assert.Same(first, Assert.Single(dict.Keys));
        Assert.Equal(2L, dict.Get(first));
    }

    [Fact]
    public void TupleCallbacksPreserveOrderRichTruthAndExceptionIdentity()
    {
        var trace = new List<string>();
        var failure = new PyValueError("hash failed");
        var verdict = new PyClass("Verdict");
        verdict.SetAttr("__bool__", PyNativeFunctions.CreateVariadic("truth", _ =>
        {
            trace.Add("truth");
            return true;
        }));
        PyInstance Element(string label)
        {
            var cls = new PyClass(label);
            cls.SetAttr("__hash__", PyNativeFunctions.CreateVariadic("hash", _ =>
            {
                trace.Add("hash:" + label);
                if (label == "fail") throw failure;
                return 17L;
            }));
            cls.SetAttr("__eq__", PyNativeFunctions.CreateVariadic("equal", args =>
            {
                trace.Add("eq:" + label + ":" + ((PyInstance)args[1]!).Class.Name);
                return new PyInstance(verdict);
            }));
            return new PyInstance(cls);
        }

        var left = new PyTuple([Element("left"), "tail"]);
        var right = new PyTuple([Element("right"), "tail"]);
        var dict = new PyDict();
        dict.Set(left, 1L);
        dict.Set(right, 2L);
        Assert.Equal(new[] { "hash:left", "hash:right", "eq:left:right", "truth" }, trace);
        Assert.Same(left, Assert.Single(dict.Keys));
        trace.Clear();
        Assert.Same(failure, Assert.Throws<PyValueError>(() =>
            dict.Set(new PyTuple([Element("fail"), Element("never")]), 0L)));
        Assert.Equal(new[] { "hash:fail" }, trace);
        Assert.Same(left, Assert.Single(dict.Keys));
        trace.Clear();
        Assert.False(Keys.Equals(new PyTuple([1L, Element("never")]), new PyTuple([2L, Element("never")])));
        Assert.Empty(trace);
        Assert.False(Keys.Equals(new PyTuple([Element("a")]), new PyTuple([Element("b"), 0L])));
        Assert.Equal(new[] { "eq:a:b", "truth" }, trace);
    }
}

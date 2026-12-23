// CLR 边界的反例：PyTuple 是开放类，派生 reader 不能凭 is PyTuple 绕过 canonical。
using System;
using System.Collections.Generic;
using RyuPy.Runtime;

sealed class DerivedReader() : PyTuple([1L]), IPyForeignExactScalar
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

static class KeyProbe
{
    static void Require(bool condition)
    {
        if (!condition) throw new Exception("key invariant");
    }

    static void Main()
    {
        IEqualityComparer<object> comparer = PyKeyComparer.Instance;
        var key = new DerivedReader();
        var tuple = new PyTuple([1L]);
        Require(comparer.GetHashCode(key) == comparer.GetHashCode(17L));
        Require(comparer.Equals(key, 17L) && comparer.Equals(17L, key));
        Require(!comparer.Equals(key, tuple) && !comparer.Equals(tuple, key));
        Require(key.Copies == 1);
        // 元组分量不是顶层字典键，不应把 foreign 精确标量转换递归套进来。
        Require(!comparer.Equals(new PyTuple([key]), new PyTuple([17L])));
        key.Alive = false;
        Require(comparer.Equals(key, key));
        foreach (Action check in new Action[] {
            () => comparer.GetHashCode(key),
            () => comparer.Equals(key, 17L),
            () => comparer.Equals(tuple, key),
        })
        {
            try { check(); throw new Exception("liveness bypass"); }
            catch (ObjectDisposedException) { }
        }
        object nan = double.NaN;
        var left = new PyTuple([new PyTuple([nan, true])]);
        var right = new PyTuple([new PyTuple([nan, 1.0])]);
        Require(comparer.Equals(left, right) && comparer.GetHashCode(left) == comparer.GetHashCode(right));
        Require(!comparer.Equals(left, new PyTuple([new PyTuple([double.NaN, 1L])])));
        Console.WriteLine("key controls passed");
    }
}

// 首次 get 也必须求 hash。覆盖未分配桶、清空和最后一项删除后的空表。
using System;
using System.Collections.Generic;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyFreshDictGetTests
{
    private static PyInstance Key(Func<object?> hash)
    {
        var cls = (PyClass)PyOps.MakeClass("Key", [], null);
        cls.SetAttr("__hash__", new PyFunction("__hash__",
            PySignature.Create("__hash__", ["self"], ["pos"], ["0"]),
            (_, _, _, _) => hash(), []));
        PyOps.FinalizeOrdinaryClass(cls);
        return new PyInstance(cls);
    }

    private static PyDict Empty(int state)
    {
        var d = new PyDict();
        if (state > 0) d.Set(1L, 2L);
        if (state == 1) d.Clear();
        if (state == 2) d.Delete(1L);
        return d;
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    public void ReentrantHashSeesInsertionAndResize(int state)
    {
        var d = Empty(state);
        var marker = new PyList();
        var key = default(PyInstance);
        int calls = 0;
        key = Key(() =>
        {
            if (++calls == 1)
            {
                d.Set(key, marker);
                for (long i = 0; i < 40; i++) d.Set(i, i);
            }
            return 1000L;
        });
        Assert.Same(marker, PyPic.CallMethod2(11, d, "get", key, new PyList()));
        Assert.Equal(2, calls);
        Assert.Equal(41, d.Count);
    }

    [Fact]
    public void RecursiveMissAndThrowRetainOrderAndIdentity()
    {
        var d = new PyDict();
        var fallback = new PyList();
        var trace = new List<string>();
        var key = default(PyInstance);
        key = Key(() =>
        {
            trace.Add("hash");
            if (trace.Count == 1)
            {
                Assert.Same(fallback, d.GetOrDefault(key, fallback));
                trace.Add("inner");
            }
            return 1000L;
        });
        Assert.Same(PyNone.Instance, PyPic.CallMethod1(12, d, "get", key));
        Assert.Equal(new[] { "hash", "hash", "inner" }, trace);
        Assert.Equal(0L, d.Version);

        var fresh = new PyDict();
        var failure = new PyValueError("hash failed");
        var bad = Key(() => { trace.Add("fail"); fresh.Set("effect", fallback); throw failure; });
        var never = Key(() => { trace.Add("never"); return 0L; });
        Assert.Same(failure, Assert.Throws<PyValueError>(() =>
            fresh.GetOrDefault(new PyTuple([bad, never]), fallback)));
        Assert.Equal(new[] { "hash", "hash", "inner", "fail" }, trace);
        Assert.Same(fallback, fresh.Get("effect"));
    }

    private sealed class ForeignNone : IPyForeignExactScalar
    {
        internal int Reads;
        internal bool Alive = true;
        public bool TryReadExactScalar(out object? value, out string? points, bool materialize = true)
        {
            Reads++;
            if (!Alive) throw new ObjectDisposedException("provider");
            value = points = null;
            return true;
        }
    }

    [Fact]
    public void UnhashableKeysCannotBypassFirstLookup()
    {
        var fallback = new PyList();
        foreach (object bad in new object[] { new PyList(), new PyDict(), new PyTuple([new PyList()]) })
            Assert.Throws<PyTypeError>(() => new PyDict().GetOrDefault(bad, fallback));
    }

    [Fact]
    public void InternalNullIsNotPythonNone()
    {
        var d = new PyDict();
        var fallback = new PyList();
        Assert.Same(fallback, d.GetOrDefault(null, fallback));
        d.Set(PyNone.Instance, 1L);
        Assert.Same(fallback, d.GetOrDefault(null, fallback));
        Assert.Equal(1L, d.GetOrDefault(PyNone.Instance, fallback));
    }

    [Fact]
    public void ForeignNoneStillChecksProviderOnEmptyMiss()
    {
        var fallback = new PyList();
        var reader = new ForeignNone();
        var d = new PyDict();
        Assert.Same(fallback, d.GetOrDefault(reader, fallback));
        Assert.Equal(1, reader.Reads);
        Assert.Same(fallback, d.GetOrDefault(PyNone.Instance, fallback));
        d.Set(PyNone.Instance, 1L);
        Assert.Equal(1L, d.GetOrDefault(reader, fallback));
        Assert.Equal(1L, d.GetOrDefault(PyNone.Instance, fallback));
        reader.Alive = false;
        Assert.Throws<ObjectDisposedException>(() => new PyDict().GetOrDefault(reader, fallback));
    }
}

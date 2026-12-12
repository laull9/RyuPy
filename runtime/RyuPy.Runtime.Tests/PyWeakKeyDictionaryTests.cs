// 显式回收只用于测试。禁止内联的辅助方法隔离 CLR 栈强根，不假设 CPython 引用计数时序。
using System.Runtime.CompilerServices;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyWeakKeyDictionaryTests
{
    private static void Collect()
    {
        GC.Collect();
        GC.WaitForPendingFinalizers();
        GC.Collect();
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (WeakReference Key, WeakReference Value) Insert(PyWeakKeyDictionary map)
    {
        var key = new PyStandardStream("stdout", null, TextWriter.Null);
        var value = new object();
        PyOps.SetItem(map, key, value);
        Assert.Same(value, PyOps.GetItem(map, key));
        return (new(key), new(value));
    }

    [Fact]
    public void IdleLiveMapReleasesDeadKeyAndValueBeforeNextOperation()
    {
        var map = new PyWeakKeyDictionary();
        var refs = Insert(map);
        Collect();
        Assert.False(refs.Key.IsAlive);
        Assert.False(refs.Value.IsAlive);
        Assert.Equal(0, PyOps.Len(map));
        GC.KeepAlive(map);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static WeakReference InsertBackReference(PyWeakKeyDictionary map)
    {
        var key = new PyInstance(new PyClass("Key"));
        PyOps.SetItem(map, key, key);
        return new(key);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static void Remove(PyWeakKeyDictionary map, WeakReference weak)
    {
        object key = weak.Target!;
        Assert.NotNull(key);
        Assert.Same(key, PyOps.GetItem(map, key));
        PyOps.DelItem(map, key);
    }

    [Fact]
    public void ValueReferencingKeyRetainsItUntilRemoved()
    {
        var map = new PyWeakKeyDictionary();
        var key = InsertBackReference(map);
        Collect();
        Remove(map, key);
        Collect();
        Assert.False(key.IsAlive);
        Assert.Equal(0, PyOps.Len(map));
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static WeakReference Replace(PyWeakKeyDictionary map, PyInstance second)
    {
        var first = new PyInstance(second.Class);
        PyOps.SetItem(map, first, 1L);
        PyOps.SetItem(map, second, 2L);
        Assert.Equal(1, PyOps.Len(map));
        Assert.Equal(2L, PyOps.GetItem(map, first));
        GC.KeepAlive(first);
        return new(first);
    }

    [Fact]
    public void EqualReplacementDoesNotReplaceTheOriginalReferent()
    {
        var cls = (PyClass)PyOps.MakeClass("EqualKey", [], null);
        cls.SetAttr("__hash__", PyNativeFunctions.Create("__hash__", ["self"], [null], 1, _ => 3L));
        cls.SetAttr("__eq__", PyNativeFunctions.Create("__eq__", ["self", "other"], [null, null], 2, _ => true));
        PyOps.FinalizeOrdinaryClass(cls);
        var map = new PyWeakKeyDictionary();
        var second = new PyInstance(cls);
        var first = Replace(map, second);
        Collect();
        Assert.False(first.IsAlive);
        Assert.Equal(0, PyOps.Len(map));
        GC.KeepAlive(second);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static PyKeyError Missing(PyWeakKeyDictionary map)
    {
        var key = new PyInstance(new PyClass("Key"));
        var error = Assert.Throws<PyKeyError>(() => PyOps.GetItem(map, key));
        Assert.Same(key, PyOps.CallValue(error.Args[0], [], [], []));
        return error;
    }

    [Fact]
    public void KeyErrorDoesNotPinAMissingKey()
    {
        var error = Missing(new PyWeakKeyDictionary());
        Collect();
        Assert.Same(PyNone.Instance, PyOps.CallValue(error.Args[0], [], [], []));
    }

    [Fact]
    public void RefuseInitialDataRatherThanDroppingIt()
    {
        Assert.Throws<PyNotImplementedError>(() => PyWeakKeyDictionary.Type.Invoke([new PyDict()], [], []));
        Assert.Throws<PyTypeError>(() => PyWeakKeyDictionary.Type.Invoke([], ["unknown"], [true]));
    }
}

// 实际游标的驻留对象与ABC类级关系；已知值层语义及旧名称不变。
using System.Collections.Generic;

namespace RyuPy.Runtime.Tests;

public sealed class PyBuiltinCursorTypesTests
{
    private static object? Subclass(object? value, object root) =>
        PyOps.CallBuiltin("issubclass", [value, root], [], []);
    private static object? Instance(object? value, object root) =>
        PyOps.CallBuiltin("isinstance", [value, root], [], []);

    [Fact]
    public void ExactCursorTypesRetainIdentityAndAgreeWithInstanceProtocols()
    {
        var dict = new PyDict();
        dict.Set("key", 7L);
        var list = new PyList([1L]);
        (IPyIterator Cursor, PyType Expected)[] cases =
        [
            (PyIter.Create(list), PyBuiltinCursorTypes.List),
            (PyIter.Create(new PyTuple([1L])), PyBuiltinCursorTypes.Tuple),
            (PyIter.Create(dict), PyBuiltinCursorTypes.DictKeys),
            (PyIter.Create(new PyDictView(dict, PyDictViewKind.Keys)), PyBuiltinCursorTypes.DictKeys),
            (PyIter.Create(new PyDictView(dict, PyDictViewKind.Values)), PyBuiltinCursorTypes.DictValues),
            (PyIter.Create(new PyDictView(dict, PyDictViewKind.Items)), PyBuiltinCursorTypes.DictItems),
            (PyIter.Create("漢"), PyBuiltinCursorTypes.String),
            (PyIter.Create(new PyBytes([1])), PyBuiltinCursorTypes.Bytes),
            (PyIter.Create(new PyByteArray([1])), PyBuiltinCursorTypes.ByteArray),
            (PyIter.Create(new PyFrozenSet([1L])), PyBuiltinCursorTypes.FrozenSet),
            (PyIter.Create(new PySet([1L])), PyBuiltinCursorTypes.Set),
            (PyIter.Create(new PyRange(0, 3, 1)), PyBuiltinCursorTypes.Range),
            (new PyDictLayoutIterator(dict, PyDictViewKind.Keys), PyBuiltinCursorTypes.DictLayout),
            (new PyEnumerateIter(PyIter.Create(list), 0), PyBuiltinCursorTypes.Enumerate),
            (new PyZipIter(new List<IPyIterator> { PyIter.Create(list) }), PyBuiltinCursorTypes.Zip),
        ];
        foreach (var (cursor, expected) in cases)
        {
            var actual = PyObject.TypeOf(cursor);
            Assert.Same(expected, actual);
            Assert.True(PyBuiltinCursorTypes.Contains(expected));
            Assert.Equal(true, Instance(cursor, expected));
            foreach (string name in new[] { "Iterable", "Iterator" })
            {
                var root = PyAbc.RootType(name);
                Assert.Equal(true, Instance(cursor, root));
                Assert.Equal(true, Subclass(actual, root));
                Assert.Equal(true, Subclass(actual, new PyTuple([root, 0L])));
            }
            Assert.Equal(false, Subclass(actual, PyAbc.RootType("Sized")));
            Assert.Equal(false, Subclass(actual, PyAbc.RootType("Container")));
        }
        // 只证明两种实际载体的共同ABC关系，不在此切合并原类型名称/身份。
        Assert.NotSame(PyBuiltinCursorTypes.Set, PyBuiltinCursorTypes.FrozenSet);
        Assert.NotSame(PyBuiltinCursorTypes.DictKeys, PyBuiltinCursorTypes.DictValues);
        Assert.NotSame(PyBuiltinCursorTypes.DictKeys, PyBuiltinCursorTypes.DictItems);
        Assert.NotSame(PyBuiltinCursorTypes.List, PyBuiltinCursorTypes.Tuple);
    }

    private sealed class HostCursor : IPyIterator
    {
        public bool MoveNext() => false;
        public object? Current() => null;
    }

    [Fact]
    public void UnprovenTypeObjectsDoNotAcquireCursorAuthority()
    {
        var root = PyAbc.RootType("Iterator");
        var fake = (PyClass)PyOps.MakeClass("list_iterator", [], null);
        PyOps.FinalizeOrdinaryClass(fake);
        Assert.Equal(false, Subclass(fake, root));
        var fakeRoot = (PyClass)PyOps.MakeClass("Iterator", [], null);
        PyOps.FinalizeOrdinaryClass(fakeRoot);
        Assert.Equal(false, Subclass(PyBuiltinCursorTypes.List, fakeRoot));
        var native = PyNativeType.DefineUnregistered("list_iterator", "unrelated", (_, _, _) => null, _ => false);
        Assert.Equal(false, Subclass(native, root));
        var host = new HostCursor();
        Assert.Equal(true, Instance(host, root)); // 保留既有值层IPyIterator行为。
        Assert.Equal(false, Subclass(PyObject.TypeOf(host), root));
        Assert.False(PyBuiltinCursorTypes.Contains(PyType.Get("iterator")));
    }
}

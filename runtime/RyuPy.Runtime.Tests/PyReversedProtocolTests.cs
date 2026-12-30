// Narrow native reverse cursor admission, backing and identity regressions.
using System;
using System.Collections.Generic;
using System.Reflection;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyReversedProtocolTests
{
    private static PyClass Plain(string name, PyClass? parent = null)
    {
        var cls = (PyClass)PyOps.MakeClass(name, parent is null ? [] : [parent], null);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void ExistingOrdinaryClassFactAndNativeAncestorAreSeparate()
    {
        var root = Plain("Ordinary");
        var child = Plain("Child", root);
        Assert.True(root.IsCompletedOrdinaryLexicalBase);
        Assert.True(child.IsCompletedOrdinaryLexicalBase);
        Assert.True(PyOps.IsOrdinaryReverseSequence(root.Invoke([], [], [])));
        Assert.True(PyOps.IsOrdinaryReverseSequence(child.Invoke([], [], [])));
        var nativeBase = PyDateTimeTzInfo.Root;
        Assert.NotNull(nativeBase.NativeDefinitionModule);
        var nativeChild = (PyClass)PyOps.PrepareRuntimeDerivedClassForMode("NativeChild", [nativeBase], false);
        PyOps.FinalizeOrdinaryClass(nativeChild);
        var nativeValue = Assert.IsType<PyInstance>(nativeChild.Invoke([], [], []));
        Assert.False(PyOps.IsOrdinaryReverseSequence(nativeValue));
        var list = (PyClass)PyOps.MakeClass("L", [PyType.Get("list")], null);
        PyOps.FinalizeOrdinaryClass(list);
        Assert.False(list.IsCompletedOrdinaryLexicalBase);
        Assert.False(PyOps.IsOrdinaryReverseSequence(list.Invoke([], [], [])));
        var dict = (PyClass)PyOps.MakeClass("D", [PyType.Get("dict")], null);
        PyOps.FinalizeOrdinaryClass(dict);
        Assert.False(dict.IsCompletedOrdinaryLexicalBase);
        Assert.False(PyOps.IsOrdinaryReverseSequence(dict.Invoke([], [], [])));
        Assert.False(PyOps.IsOrdinaryReverseSequence(2L));
        Assert.False(PyOps.IsOrdinaryReverseSequence(new PyTuple([1L])));
        Assert.False(PyOps.IsOrdinaryReverseSequence(new PyValueError("ordinary-control")));
        Assert.False(PyOps.IsOrdinaryReverseSequence(new PyList()));
        Assert.False(PyOps.IsOrdinaryReverseSequence(new PyDict()));
        Assert.False(PyOps.IsOrdinaryReverseSequence("text"));
    }

    private static object? Field(PyList list, string field) =>
        typeof(PyList).GetField(field, BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(list);
    private static IPyIterator Root(PyList list) => Assert.IsAssignableFrom<IPyIterator>(
        PyOps.CallValue(PyObject.GetAttr(PyType.Get("list"), "__reversed__"), [list], [], []));
    private static IPyIterator Builtin(PyList list) => Assert.IsAssignableFrom<IPyIterator>(
        PyOps.CallBuiltin("reversed", [list], [], []));
    private static PyList Numeric()
    {
        var list = Assert.IsType<PyList>(PyNumericListOps.Create());
        foreach (double value in new[] { 1.5, 2.5, 3.5 }) PyNumericListOps.AppendF64(list, value);
        return list;
    }

    [Fact]
    public void ExistingListRootCursorKeepsNumericBackingAndBoxIdentity()
    {
        var list = Numeric();
        object backing = Field(list, "_numeric")!;
        Assert.NotNull(backing);
        Assert.Null(Field(list, "_items"));
        var root = Root(list);
        Assert.Same(backing, Field(list, "_numeric"));
        Assert.Null(Field(list, "_items"));
        var boxed = list.GetItem(2L);
        PyNumericListOps.AppendF64(list, 4.5);
        Assert.True(root.MoveNext());
        Assert.Same(boxed, root.Current());
        list.DelItem(0L);
        Assert.True(root.MoveNext());
        Assert.Same(boxed, root.Current());
        Assert.True(root.MoveNext());
        Assert.Equal(2.5, root.Current());
        Assert.False(root.MoveNext());
        Assert.Same(backing, Field(list, "_numeric"));
        Assert.Null(Field(list, "_items"));
        var oldList = Numeric();
        var old = Builtin(oldList);
        Assert.Null(Field(oldList, "_items"));
        Assert.NotNull(Field(oldList, "_numeric"));
        Assert.Equal(root.GetType(), old.GetType());
        var last = oldList.GetItem(2L);
        Assert.True(old.MoveNext());
        Assert.Same(last, old.Current());
    }

    [Fact]
    public void ExistingListRootCursorKeepsBooleanBackingAndPublishedAlias()
    {
        var list = Assert.IsType<PyList>(PyOps.Binary(PyOps.Mul, new PyList([true]), 3L));
        object backing = Field(list, "_booleans")!;
        Assert.NotNull(backing);
        var root = Root(list);
        list.SetItem(2, false);
        Assert.True(root.MoveNext());
        Assert.Equal(false, root.Current());
        Assert.Same(backing, Field(list, "_booleans"));
        Assert.Null(Field(list, "_items"));
        var old = Assert.IsType<PyList>(PyOps.Binary(PyOps.Mul, new PyList([true]), 3L));
        var snapshot = Builtin(old);
        Assert.Null(Field(old, "_items"));
        Assert.NotNull(Field(old, "_booleans"));
        old.SetItem(2, false);
        Assert.True(snapshot.MoveNext());
        Assert.Equal(false, snapshot.Current());
        object marker = new();
        var published = new PyList([new object(), new object(), new object()]);
        var alias = published.Items;
        var direct = Builtin(published);
        alias[2] = marker;
        Assert.True(direct.MoveNext());
        Assert.Same(marker, direct.Current());
        Assert.Same(alias, published.Items);
    }

    [Fact]
    public void OrdinaryCursorReentryUsesSharedIndexAndReleasesSourceOnError()
    {
        var cls = Plain("Seq");
        int lenCalls = 0;
        IPyIterator? cursor = null;
        bool nested = false;
        bool fail = false;
        var error = new PyValueError("shared");
        PyObject.SetAttr(cls, "__len__", PyNativeFunctions.Create("__len__", ["self"], [null], 1, _ =>
        {
            lenCalls++;
            return 3L;
        }));
        PyObject.SetAttr(cls, "__getitem__", PyNativeFunctions.Create("__getitem__", ["self", "index"], [null, null], 2, args =>
        {
            if (fail) throw error;
            if (!nested)
            {
                nested = true;
                Assert.True(cursor!.MoveNext());
                Assert.Equal(args[1], cursor.Current());
            }
            return args[1];
        }));
        var source = cls.Invoke([], [], []);
        cursor = Assert.IsAssignableFrom<IPyIterator>(PyOps.CallBuiltin("reversed", [source], [], []));
        Assert.Equal(1, lenCalls);
        Assert.True(cursor.MoveNext());
        Assert.Equal(2L, cursor.Current());
        Assert.True(cursor.MoveNext());
        Assert.Equal(0L, cursor.Current());
        Assert.False(cursor.MoveNext());
        Assert.False(cursor.MoveNext());
        Assert.Null(cursor.GetType().GetField("_source", BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(cursor));
        fail = true;
        cursor = Assert.IsAssignableFrom<IPyIterator>(PyOps.CallBuiltin("reversed", [source], [], []));
        Assert.Same(error, Assert.Throws<PyValueError>(() => cursor.MoveNext()));
        Assert.False(cursor.MoveNext());
        Assert.Null(cursor.GetType().GetField("_source", BindingFlags.Instance | BindingFlags.NonPublic)!.GetValue(cursor));
    }
}

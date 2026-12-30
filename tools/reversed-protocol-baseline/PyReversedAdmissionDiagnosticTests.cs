// Test-only diagnostic of existing native reverse cursor evidence; no runtime edits.
using System;
using System.Collections.Generic;
using System.Reflection;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyReversedAdmissionDiagnosticTests
{
    private static PyClass Plain(string name, PyClass? parent = null)
    {
        var cls = (PyClass)PyOps.MakeClass(name, parent is null ? [] : [parent], null);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    // Test-only conservative candidate shape; does not alter the actual reversed implementation.
    private static bool Candidate(object? value)
    {
        if (value is not PyInstance { ForeignInstance: null } instance || value.GetType() != typeof(PyInstance))
            return false;
        var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        for (PyClass? cls = instance.Class; cls is not null; cls = cls.BaseClass)
            if (!seen.Add(cls) || !cls.IsCompletedOrdinaryLexicalBase || cls.NativeDefinitionModule is not null
                || cls.Template is not null || cls.HasSlotLayout || cls.HasMultipleInheritance
                || cls.HasDictC3Layout || cls.IsLexicalFactoryFamily || cls.HasForeignHierarchy || cls.ForeignClass is not null)
                return false;
        return true;
    }

    [Fact]
    public void ExistingOrdinaryClassFactAndNativeAncestorAreSeparate()
    {
        var root = Plain("Ordinary");
        var child = Plain("Child", root);
        Assert.True(root.IsCompletedOrdinaryLexicalBase);
        Assert.True(child.IsCompletedOrdinaryLexicalBase);
        Assert.True(Candidate(root.Invoke([], [], [])));
        Assert.True(Candidate(child.Invoke([], [], [])));
        var nativeBase = PyDateTimeTzInfo.Root;
        Assert.NotNull(nativeBase.NativeDefinitionModule);
        var nativeChild = (PyClass)PyOps.PrepareRuntimeDerivedClassForMode("NativeChild", [nativeBase], false);
        PyOps.FinalizeOrdinaryClass(nativeChild);
        var nativeValue = Assert.IsType<PyInstance>(nativeChild.Invoke([], [], []));
        Assert.False(Candidate(nativeValue));
        var list = (PyClass)PyOps.MakeClass("L", [PyType.Get("list")], null);
        PyOps.FinalizeOrdinaryClass(list);
        Assert.False(list.IsCompletedOrdinaryLexicalBase);
        Assert.False(Candidate(list.Invoke([], [], [])));
        var dict = (PyClass)PyOps.MakeClass("D", [PyType.Get("dict")], null);
        PyOps.FinalizeOrdinaryClass(dict);
        Assert.False(dict.IsCompletedOrdinaryLexicalBase);
        Assert.False(Candidate(dict.Invoke([], [], [])));
        Assert.False(Candidate(2L));
        Assert.False(Candidate(new PyTuple([1L])));
        Assert.False(Candidate(new PyValueError("ordinary-control")));
        Assert.False(Candidate(new PyList()));
        Assert.False(Candidate(new PyDict()));
        Assert.False(Candidate("text"));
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
        Assert.NotNull(Field(oldList, "_items"));
        Assert.Null(Field(oldList, "_numeric"));
        Assert.NotEqual(root.GetType(), old.GetType());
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
        Assert.NotNull(Field(old, "_items"));
        Assert.Null(Field(old, "_booleans"));
        old.SetItem(2, false);
        Assert.True(snapshot.MoveNext());
        Assert.Equal(true, snapshot.Current());
        object marker = new();
        var published = new PyList([new object(), new object(), new object()]);
        var alias = published.Items;
        var direct = Root(published);
        alias[2] = marker;
        Assert.True(direct.MoveNext());
        Assert.Same(marker, direct.Current());
        Assert.Same(alias, published.Items);
    }
}

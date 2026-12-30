// Test-only proof of existing class/layout facts. Does not add a production iterator predicate.
using System;
using System.Collections.Generic;
using Xunit;
using Xunit.Abstractions;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class OrdinaryMinMaxBaselineTests
{
    private readonly ITestOutputHelper output;
    public OrdinaryMinMaxBaselineTests(ITestOutputHelper output) => this.output = output;

    // Same conservative facts independently proven for reverse iteration; not a call to a new product.
    private static bool ExistingOrdinaryFacts(object? value)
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

    private static PyClass Plain(string name, PyClass? parent = null)
    {
        var cls = (PyClass)PyOps.MakeClass(name, parent is null ? [] : [parent], null);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void ExistingCompletedOrdinaryFactsAndExcludedActualCarriers()
    {
        var root = Plain("OrdinarySource");
        var child = Plain("OrdinaryChild", root);
        Assert.True(ExistingOrdinaryFacts(root.Invoke([], [], [])));
        Assert.True(ExistingOrdinaryFacts(child.Invoke([], [], [])));
        var unfinished = (PyClass)PyOps.MakeClass("HostUnfinished", [], null);
        Assert.False(ExistingOrdinaryFacts(unfinished.Invoke([], [], [])));

        // Original actual native ancestry and builtin-layout negative controls.
        var nativeBase = PyDateTimeTzInfo.Root;
        Assert.NotNull(nativeBase.NativeDefinitionModule);
        var nativeChild = (PyClass)PyOps.PrepareRuntimeDerivedClassForMode("OrdinaryMinMaxNativeChild", [nativeBase], false);
        PyOps.FinalizeOrdinaryClass(nativeChild);
        Assert.False(ExistingOrdinaryFacts(Assert.IsType<PyInstance>(nativeChild.Invoke([], [], []))));
        var list = (PyClass)PyOps.MakeClass("L", [PyType.Get("list")], null);
        PyOps.FinalizeOrdinaryClass(list);
        Assert.False(ExistingOrdinaryFacts(list.Invoke([], [], [])));
        var dict = (PyClass)PyOps.MakeClass("D", [PyType.Get("dict")], null);
        PyOps.FinalizeOrdinaryClass(dict);
        Assert.False(ExistingOrdinaryFacts(dict.Invoke([], [], [])));
        Assert.False(ExistingOrdinaryFacts(new PyList()));
        Assert.False(ExistingOrdinaryFacts(new PyTuple([])));
        Assert.False(ExistingOrdinaryFacts(new PyValueError("not source")));
        output.WriteLine("ORD_MINMAX_FACTS root=True child=True unfinished=False native_ancestor=False list=False dict=False tuple=False exception=False");
    }

    [Fact]
    public void ActualDistinctPlainSourceAndCursorStillEagerInParent()
    {
        var events = new List<string>();
        int i = 0;
        object one = 1L, two = 2L;
        var cursorClass = (PyClass)PyOps.MakeClass("Cursor", [], null);
        var cursorIter = PyNativeFunctions.Create("__iter__", ["self"], [null], 1, args =>
        { events.Add("cursor_iter"); return args[0]; });
        var cursorNext = PyNativeFunctions.Create("__next__", ["self"], [null], 1, args =>
        {
            events.Add($"next:{++i}");
            return i == 1 ? one : i == 2 ? two : throw new PyStopIteration();
        });
        cursorClass.SetAttr("__iter__", cursorIter);
        cursorClass.SetAttr("__next__", cursorNext);
        PyOps.FinalizeOrdinaryClass(cursorClass);
        object cursor = cursorClass.Invoke([], [], [])!;
        var sourceBase = (PyClass)PyOps.MakeClass("Source", [], null);
        var sourceIter = PyNativeFunctions.Create("__iter__", ["self"], [null], 1, _ =>
        { events.Add("source_iter"); return cursor; });
        sourceBase.SetAttr("__iter__", sourceIter);
        PyOps.FinalizeOrdinaryClass(sourceBase);
        var sourceClass = Plain("SourceChild", sourceBase);
        object source = sourceClass.Invoke([], [], [])!;
        Assert.True(ExistingOrdinaryFacts(source));
        Assert.True(ExistingOrdinaryFacts(cursor));
        Assert.True(sourceClass.TryLookup("__iter__", out var owner, out var raw));
        Assert.Same(sourceBase, owner);
        Assert.Same(sourceIter, Assert.IsType<PyFunction>(raw));
        Assert.True(cursorClass.TryLookup("__next__", out owner, out raw));
        Assert.Same(cursorClass, owner);
        Assert.Same(cursorNext, Assert.IsType<PyFunction>(raw));
        var key = PyNativeFunctions.Create("key", ["x"], [null], 1, args =>
        { events.Add($"key:{args[0]}"); return args[0]; });
        Assert.Same(one, PyOps.CallBuiltin("min", [source], ["key"], [key]));
        Assert.Equal(new[] { "source_iter", "cursor_iter", "next:1", "next:2", "next:3", "key:1", "key:2" }, events);
        output.WriteLine("ORD_MINMAX_OLD owner_and_plain_slots=True result_identity=True source_once=True cursor_iter_once=True eager_keys=True");
    }
}

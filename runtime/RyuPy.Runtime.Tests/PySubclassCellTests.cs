using System;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PySubclassCellTests
{
    private static object Context()
    {
        object? context = null;
        string name = "subclass_cell_" + Guid.NewGuid().ToString("N");
        PyModules.RegisterInstanceSourceLocated(name, "", "class.py", 1, "/virtual/class.py", false,
            value => context = value);
        PyModuleInstances.Execute(PyModuleInstances.Create(name));
        return context!;
    }

    private static PyFunction Hook(object context, Func<PyClass, object?> callback, bool usesSuper = false) =>
        PyModuleInstances.CreateOwnedFunction(context, "__init_subclass__",
            PySignature.Create("__init_subclass__", ["cls"], ["pos"], ["0"]),
            (_, _, args, _, _) => callback(Assert.IsType<PyClass>(Assert.Single(args))), [], usesSuper, null);

    private static PyClass New(object context, PyClass? parent = null, object? hook = null)
    {
        var cls = (PyClass)PyModuleInstances.CreateClass(context, "C", parent is null ? [] : [parent]);
        if (hook is not null) cls.SetAttr("__init_subclass__", hook);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void FilledBeforeHookAndRetainedOnEscape(bool fail)
    {
        object context = Context(), cell = PyOps.CellNew();
        int calls = 0;
        PyClass? escaped = null;
        var parent = New(context, null, Hook(context, child =>
        {
            escaped = child;
            ++calls;
            Assert.Same(child, PyOps.CellGet(cell, "__class__"));
            if (fail) throw new PyValueError("stop");
            child.SetAttr("token", 42L);
            return 99L;
        }));
        var cls = New(context, parent, Hook(context, _ => throw new Exception("own hook called")));
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ClassCellGuard(cls));
        if (fail)
            Assert.Equal("stop", Assert.Throws<PyValueError>(() => PyModuleInstances.FinishSubclassCell(cell, cls)).Message);
        else
        {
            PyModuleInstances.FinishSubclassCell(cell, cls);
            Assert.Equal(42L, PyObject.GetAttr(cls, "token"));
        }
        Assert.Same(cls, escaped);
        Assert.Same(cls, PyOps.CellGet(cell, "__class__"));
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.FinishSubclassCell(cell, cls));
        Assert.Equal(1, calls);
    }

    [Fact]
    public void LookupUsesNearestLiveClassMethod()
    {
        object context = Context();
        var root = New(context);
        var parent = New(context, root);
        var cls = New(context, parent);
        root.SetAttr("__init_subclass__", new PyClassMethod(Hook(context, _ => throw new Exception("wrong parent"))));
        int calls = 0;
        parent.SetAttr("__init_subclass__", new PyClassMethod(Hook(context, actual =>
        {
            ++calls;
            Assert.Same(cls, actual);
            return PyNone.Instance;
        })));
        PyModuleInstances.FinishSubclassCell(PyOps.CellNew(), cls);
        Assert.Equal(1, calls);
    }

    [Fact]
    public void UnsupportedBeforeFill()
    {
        var context = Context();
        var parent = New(context);
        var fn = Hook(context, _ => throw new Exception("hook must not run"));
        foreach (object value in new object[] { fn, new PyStaticMethod(fn), PyNone.Instance,
            new PyClassMethod(Hook(context, _ => null, true)), new PyClassMethod(PyNone.Instance) })
        {
            var cls = New(context, parent);
            parent.SetAttr("__init_subclass__", value);
            var cell = PyOps.CellNew();
            Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.FinishSubclassCell(cell, cls));
            Assert.Throws<PyUnboundLocalError>(() => PyOps.CellGet(cell, "__class__"));
        }
        parent.SetAttr("__init_subclass__", new PyClassMethod(fn));
        var descriptor = new PyClass("Descriptor");
        descriptor.SetAttr("__set_name__", PyNone.Instance);
        var child = New(context, parent);
        child.SetAttr("field", new PyInstance(descriptor));
        var empty = PyOps.CellNew();
        Assert.Contains("__set_name__", Assert.Throws<PyNotImplementedError>(
            () => PyModuleInstances.FinishSubclassCell(empty, child)).Message);
        Assert.Throws<PyUnboundLocalError>(() => PyOps.CellGet(empty, "__class__"));
    }

    [Fact]
    public void NoHookStillFills()
    {
        object context = Context(), cell = PyOps.CellNew();
        var child = New(context, New(context));
        PyModuleInstances.FinishSubclassCell(cell, child);
        Assert.Same(child, PyOps.CellGet(cell, "__class__"));
    }
}

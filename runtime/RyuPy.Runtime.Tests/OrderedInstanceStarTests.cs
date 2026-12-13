using System;
using System.Linq;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class OrderedInstanceStarTests
{
    private static string Owner() => "ordered_" + Guid.NewGuid().ToString("N");

    private static void Register(string p, string name, PyModuleExecute body)
    {
        bool owner = p == name;
        string path = "/virtual/" + p + "/" + (owner ? "__init__" : name[(p.Length + 1)..]) + ".py";
        PyModules.RegisterInstanceSourceLocated(name, p, path, 1, path, owner, body);
    }

    private static void Bind(string p) => PyModuleInstances.BindOrderedStarPlan(p, p + ".first," + p + ".last");
    private static void Site(object c, string p, string child) =>
        PyModuleInstances.ImportOrderedInstanceStar(c, p, p + "." + child);
    private static string[] Public(PyModule m) =>
        Assert.IsType<PyDict>(m.GetAttr("__dict__")).Keys.Cast<string>().Where(k => !k.StartsWith('_')).ToArray();

    [Fact]
    public void RealOrderFreshAttemptAndCompletedChildrenAreNotReattached()
    {
        string p = Owner();
        object? prior = null;
        PyModule? failed = null;
        int starts = 0;
        object item = new PyList([]);
        Register(p, p, c =>
        {
            if (prior is not null)
                Assert.Throws<PyNotImplementedError>(() => Site(prior, p, "first"));
            Site(c, p, "first");
            Site(c, p, "last");
            if (prior is null)
            {
                prior = c;
                failed = PyModules.Import(p);
                throw new PyValueError("after all sites");
            }
        });
        Register(p, p + ".first", c =>
        {
            ++starts;
            PyModuleInstances.StoreName(c, "item", 1L);
            PyModuleInstances.StoreName(c, "prior", 2L);
        });
        Register(p, p + ".last", c =>
        {
            ++starts;
            Assert.Equal(1L, PyModules.Import(p).GetAttr("item"));
            PyModuleInstances.StoreName(c, "item", item);
            PyModuleInstances.StoreName(c, "z", 3L);
        });
        Bind(p);
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.Execute(PyModuleInstances.Create(p)));
        Assert.Throws<PyValueError>(() => PyModules.Import(p));
        Assert.NotNull(failed);
        Assert.Equal(new[] { "first", "item", "prior", "last", "z" }, Public(failed));
        Assert.Same(item, failed.GetAttr("item"));
        PyModules.Import(p + ".last").SetAttr("z", 4L);
        var current = PyModules.Import(p);
        Assert.NotSame(failed, current);
        Assert.Equal(2, starts);
        Assert.Equal(new[] { "item", "prior", "z" }, Public(current));
        Assert.Same(item, current.GetAttr("item"));
        Assert.Equal(3L, failed.GetAttr("z"));
        Assert.Equal(4L, current.GetAttr("z"));
    }

    [Theory]
    [InlineData("reverse", 0)]
    [InlineData("duplicate", 1)]
    [InlineData("missing", 1)]
    [InlineData("reenter", 1)]
    [InlineData("old", 0)]
    [InlineData("caught", 0)]
    [InlineData("replaced", 1)]
    public void OrderAndContextAreNotTransferable(string mode, int startsExpected)
    {
        string p = Owner();
        int starts = 0;
        object? active = null;
        Register(p, p, c =>
        {
            active = c;
            if (mode == "reverse") Site(c, p, "last");
            if (mode == "caught")
            {
                Assert.Throws<PyNotImplementedError>(() => Site(c, p, "last"));
                return;
            }
            if (mode == "old") PyModuleInstances.ImportInstanceStarWithStableOverlap(c, p, p + ".first");
            Site(c, p, "first");
            if (mode == "duplicate") Site(c, p, "first");
            if (mode != "missing") Site(c, p, "last");
        });
        Register(p, p + ".first", _ =>
        {
            starts++;
            if (mode == "reenter")
                Assert.Throws<PyNotImplementedError>(() => Site(active!, p, "last"));
        });
        Register(p, p + ".last", _ => starts++);
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.BindOrderedStarPlan(p, p + ".first," + p + ".first"));
        Bind(p);
        Assert.Throws<PyNotImplementedError>(() => Bind(p));
        if (mode == "replaced") Register(p, p + ".last", _ => starts++);
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(p));
        Assert.Equal(startsExpected, starts);
        Assert.False(PyModules.TryCached(p, out _));
        Assert.False(PyModules.TryCached(p + ".last", out _));
    }

    [Fact]
    public void UnsafeSecondEdgeDoesNotErasePriorWritesOrWriteAnyOfItsKeys()
    {
        string p = Owner();
        PyModule? held = null;
        object old = new PyList([]);
        Register(p, p, c =>
        {
            held = PyModules.Import(p);
            Site(c, p, "first");
            Site(c, p, "last");
        });
        Register(p, p + ".first", c => PyModuleInstances.StoreName(c, "item", old));
        Register(p, p + ".last", c =>
        {
            PyModuleInstances.StoreName(c, "head", 7L);
            PyModuleInstances.StoreName(c, "item", 3L);
        });
        Bind(p);
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(p));
        Assert.NotNull(held);
        Assert.Equal(new[] { "first", "item", "last" }, Public(held));
        Assert.Same(old, held.GetAttr("item"));
        Assert.False(PyModules.TryCached(p, out _));
        Assert.True(PyModules.TryCached(p + ".last", out _));
    }
}

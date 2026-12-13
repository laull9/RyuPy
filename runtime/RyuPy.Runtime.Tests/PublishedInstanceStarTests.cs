using System;
using System.Linq;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PublishedInstanceStarTests
{
    private const string Key = "__badge__";
    private sealed class Token
    {
        public override bool Equals(object? other) => throw new InvalidOperationException("value equality");
        public override int GetHashCode() => throw new InvalidOperationException("value hashing");
    }

    private static void Code(string p, string name, PyModuleExecute body)
    {
        bool owner = p == name;
        string file = "/virtual/" + p + "/" + (owner ? "__init__" : name[(p.Length + 1)..]) + ".py";
        PyModules.RegisterInstanceSourceLocated(name, p, file, 1, file, owner, body);
    }

    private static string Install(Action<string, object> owner, Action<string, object> source,
        Action<string, object> reader)
    {
        string p = "published_" + Guid.NewGuid().ToString("N");
        Code(p, p, c => owner(p, c));
        Code(p, p + ".issuer", c => source(p, c));
        Code(p, p + ".reader", c => reader(p, c));
        PyModuleInstances.BindOrderedStarPlan(p, p + ".issuer," + p + ".reader");
        return p;
    }

    private static void Start(string p, object c)
    {
        PyModuleInstances.ImportOrderedInstanceStar(c, p, p + ".issuer");
        PyModuleInstances.PublishOrderedName(c, p + ".issuer", Key);
    }

    private static void End(string p, object c) =>
        PyModuleInstances.ImportOrderedInstanceStar(c, p, p + ".reader");

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void EarlyFailureReleasesLeaseAndLateFailurePreservesWarmReader(bool early)
    {
        object a = new Token(), b = new Token();
        int sources = 0, readers = 0, parents = 0;
        PyModule? retained = null;
        object? oldContext = null;
        string p = Install((p, c) =>
        {
            parents++;
            Start(p, c);
            retained ??= PyModules.Import(p);
            End(p, c);
            if (parents == 1) throw new PyValueError("owner");
        }, (_, c) =>
        {
            sources++;
            PyModuleInstances.StoreName(c, Key, a);
        }, (p, c) =>
        {
            readers++;
            if (oldContext is not null)
                Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ReadOrderedParent(oldContext, p, Key));
            oldContext = c;
            PyModuleInstances.ReadOrderedParent(c, p, Key);
            PyModuleInstances.StoreName(c, "record", PyModuleInstances.LoadName(c, Key));
            if (early && readers == 1) throw new PyValueError("reader");
        });
        PyModuleInstances.BindOrderedParentRead(p, Key);
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.Execute(PyModuleInstances.Create(p + ".reader")));
        var failure = Assert.Throws<PyValueError>(() => PyModules.Import(p));
        Assert.Contains(early ? "reader" : "owner", failure.Message);
        Assert.False(PyModules.TryCached(p, out _));
        Assert.True(PyModules.TryCached(p + ".issuer", out var issuer));
        Assert.Equal(!early, PyModules.TryCached(p + ".reader", out var cached));
        Assert.NotNull(retained);
        Assert.Same(a, retained.GetAttr(Key));
        issuer.SetAttr(Key, b);
        var fresh = PyModules.Import(p);
        Assert.Same(b, fresh.GetAttr(Key));
        Assert.Same(early ? b : a, fresh.GetAttr("record"));
        Assert.Throws<PyAttributeError>(() => fresh.GetAttr("issuer"));
        if (early) Assert.Same(PyModules.Import(p + ".reader"), fresh.GetAttr("reader"));
        else
        {
            Assert.Throws<PyAttributeError>(() => fresh.GetAttr("reader"));
            Assert.Same(cached, PyModules.Import(p + ".reader"));
        }
        Assert.Equal(1, sources);
        Assert.Equal(early ? 2 : 1, readers);
        Assert.Equal(2, parents);
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ReadOrderedParent(oldContext!, p, Key));
    }

    [Theory]
    [InlineData("absent")]
    [InlineData("source")]
    [InlineData("parent")]
    [InlineData("both")]
    [InlineData("alias")]
    [InlineData("omitted")]
    [InlineData("duplicate")]
    [InlineData("wrong-context")]
    [InlineData("wrong-key")]
    [InlineData("collision")]
    public void UnsupportedReadsNeverDiscoverAChildOrUseFallback(string mode)
    {
        object a = new Token(), b = new Token();
        object? owner = null;
        int fallbacks = 0;
        string p = Install((name, c) =>
        {
            owner = c;
            Start(name, c);
            if (mode == "collision") Code(name, name + "." + Key, _ => fallbacks++);
            End(name, c);
        }, (_, c) =>
        {
            if (mode != "absent") PyModuleInstances.StoreName(c, Key, a);
        }, (name, c) =>
        {
            if (mode == "omitted") return;
            if (mode is "parent" or "both") PyModules.Import(name).SetAttr(Key, b);
            if (mode is "source" or "both") PyModules.Import(name + ".issuer").SetAttr(Key, b);
            if (mode == "alias") PyModuleInstances.StoreName(c, Key, a);
            PyModuleInstances.ReadOrderedParent(mode == "wrong-context" ? owner! : c, name,
                mode == "wrong-key" ? "_other" : Key);
            if (mode == "duplicate") PyModuleInstances.ReadOrderedParent(c, name, Key);
        });
        PyModuleInstances.BindOrderedParentRead(p, Key);
        var error = Assert.Throws<PyNotImplementedError>(() => PyModules.Import(p));
        if (mode is "absent" or "collision") Assert.Contains("child discovery not authorized", error.Message);
        Assert.Equal(0, fallbacks);
        Assert.False(PyModules.TryCached(p, out _));
        Assert.True(PyModules.TryCached(p + ".issuer", out _));
        Assert.False(PyModules.TryCached(p + ".reader", out _));
        Assert.False(PyModules.TryCached(p + "." + Key, out _));
    }

    [Fact]
    public void NamedFirstLoadsOnlyAtTheSiteAndRetriesWithoutReattaching()
    {
        int parents = 0, sources = 0, readers = 0;
        object a = new Token(), b = new Token();
        PyModule? old = null;
        string p = Install((name, c) =>
        {
            parents++;
            var parent = PyModules.Import(name);
            old ??= parent;
            Assert.Throws<PyAttributeError>(() => parent.GetAttr(Key));
            Assert.Throws<PyAttributeError>(() => parent.GetAttr("issuer"));
            PyModuleInstances.PublishOrderedName(c, name + ".issuer", Key);
            Assert.Same(parents == 1 ? a : b, parent.GetAttr(Key));
            Assert.Throws<PyAttributeError>(() => parent.GetAttr("item"));
            PyModuleInstances.ImportOrderedInstanceStar(c, name, name + ".issuer");
            Assert.Same(a, parent.GetAttr("item"));
            End(name, c);
            if (parents == 1) throw new PyValueError("owner");
        }, (name, c) =>
        {
            sources++;
            var parent = PyModules.Import(name);
            Assert.Same(old, parent);
            Assert.Throws<PyAttributeError>(() => parent.GetAttr(Key));
            Assert.Throws<PyAttributeError>(() => parent.GetAttr("issuer"));
            PyModuleInstances.StoreName(c, Key, a);
            PyModuleInstances.StoreName(c, "item", a);
        }, (name, c) =>
        {
            readers++;
            Assert.Same(a, PyModules.Import(name).GetAttr("item"));
            PyModuleInstances.ReadOrderedParent(c, name, Key);
            PyModuleInstances.StoreName(c, "seen", PyModuleInstances.LoadName(c, Key));
        });
        PyModuleInstances.BindNamedBeforeStar(p, Key);
        Assert.Equal(0, sources);
        Assert.False(PyModules.TryCached(p + ".issuer", out _));
        Assert.Throws<PyValueError>(() => PyModules.Import(p));
        Assert.False(PyModules.TryCached(p, out _));
        Assert.True(PyModules.TryCached(p + ".issuer", out var issuer));
        issuer.SetAttr(Key, b);
        var newer = PyModules.Import(p);
        Assert.NotSame(old, newer);
        Assert.Same(a, old!.GetAttr(Key));
        Assert.Same(b, newer.GetAttr(Key));
        Assert.Same(a, newer.GetAttr("seen"));
        Assert.Throws<PyAttributeError>(() => newer.GetAttr("issuer"));
        Assert.Throws<PyAttributeError>(() => newer.GetAttr("reader"));
        Assert.Equal((2, 1, 1), (parents, sources, readers));
    }

    [Theory]
    [InlineData("star-first")]
    [InlineData("already-bound")]
    [InlineData("missing")]
    [InlineData("hook")]
    [InlineData("parent")]
    [InlineData("issuer")]
    [InlineData("both")]
    [InlineData("source-child")]
    [InlineData("source-error")]
    public void NamedFirstNeverGuessesOrUsesAReplacement(string mode)
    {
        int sources = 0;
        object a = new Token(), b = new Token();
        PyModule? old = null;
        string p = Install((name, c) =>
        {
            old = PyModules.Import(name);
            if (mode == "star-first")
                PyModuleInstances.ImportOrderedInstanceStar(c, name, name + ".issuer");
            if (mode == "already-bound") old.SetAttr(Key, a);
            if (mode == "source-child") Code(name, name + ".issuer." + Key, _ => throw new InvalidOperationException());
            PyModuleInstances.PublishOrderedName(c, name + ".issuer", Key);
            if (mode is "parent" or "both") old.SetAttr(Key, b);
            if (mode is "issuer" or "both") PyModules.Import(name + ".issuer").SetAttr(Key, b);
            PyModuleInstances.ImportOrderedInstanceStar(c, name, name + ".issuer");
            End(name, c);
        }, (_, c) =>
        {
            sources++;
            if (mode == "source-error") throw new PyValueError("source body");
            if (mode == "hook") PyModuleInstances.StoreName(c, "__getattr__", a);
            if (mode != "missing") PyModuleInstances.StoreName(c, Key, a);
            PyModuleInstances.StoreName(c, "item", a);
        }, (_, _) => throw new InvalidOperationException());
        PyModuleInstances.BindNamedBeforeStar(p, Key);
        if (mode == "source-error")
            Assert.Contains("source body", Assert.Throws<PyValueError>(() => PyModules.Import(p)).Message);
        else Assert.Throws<PyNotImplementedError>(() => PyModules.Import(p));
        Assert.Equal(mode is "star-first" or "already-bound" or "source-child" ? 0 : 1, sources);
        Assert.False(PyModules.TryCached(p, out _));
        Assert.False(PyModules.TryCached(p + ".reader", out _));
        Assert.Equal(sources == 1 && mode != "source-error", PyModules.TryCached(p + ".issuer", out _));
        Assert.Throws<PyAttributeError>(() => old!.GetAttr("item"));
    }

    [Theory]
    [InlineData(".issuer", false)]
    [InlineData("." + Key, false)]
    [InlineData(".issuer." + Key, false)]
    [InlineData(".issuer", true)]
    [InlineData("." + Key, true)]
    [InlineData(".issuer." + Key, true)]
    public void NamedFirstRejectsInactiveAliasesBeforeAnyBody(string suffix, bool afterBind)
    {
        int calls = 0;
        string p = Install((_, _) => calls++, (_, _) => calls++, (_, _) => calls++);
        if (afterBind) PyModuleInstances.BindNamedBeforeStar(p, Key);
        string pending = p + suffix;
        string file = System.IO.Path.GetFullPath(pending + ".py");
        PyModules.RegisterCandidateInstance(pending, pending[..pending.LastIndexOf('.')], file, 1,
            file, false, _ => calls++);
        try
        {
            if (afterBind) Assert.Throws<PyNotImplementedError>(() => PyModules.Import(p));
            else Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.BindNamedBeforeStar(p, Key));
            Assert.Equal(0, calls);
            Assert.False(PyModules.TryCached(p, out _));
            Assert.False(PyModules.TryCached(p + ".issuer", out _));
            Assert.False(PyModules.TryCached(pending, out _));
        }
        finally
        {
            // 全域候选清单由其它独立测试配置；只移除此用例的唯一未激活项。
            var table = (System.Collections.IDictionary)typeof(PyModules).GetField("CandidateCode",
                System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic)!.GetValue(null)!;
            table.Remove(pending);
        }
    }

    [Fact]
    public void MetadataAndRegisteredChildAreNotPublicationKeys()
    {
        string p = Install((_, _) => { }, (_, _) => { }, (_, _) => { });
        Code(p, p + "._child", _ => throw new InvalidOperationException());
        foreach (string key in new[] { "__name__", "__loader__", "__all__", "__spec__", "__dict__", "__class__", "__path__", "_child", "public", "_a.b" })
            Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.BindOrderedParentRead(p, key));
    }
}

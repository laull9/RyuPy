// 绝对 from 导入的循环重入：缓存中的半成品可读，父属性必须等子模块成功。
using RyuPy.Runtime;
using Fixture = RyuPy.Runtime.Tests.SourceImportFixture;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyPendingChildTests
{
    [Theory]
    [InlineData(0, false)]
    [InlineData(1, false)]
    [InlineData(1, true)]
    public void ReentryReturnsTheInFlightObjectButDoesNotPublishIt(long kind, bool childPackage)
    {
        string root = Fixture.Unique(), child = root + ".part";
        var source = new Fixture(root, true, kind: kind);
        var parent = PyModules.Import(root);
        var failure = new PyRuntimeError("first attempt");
        var seen = new List<PyModule>();
        _ = new Fixture(child, childPackage, () =>
        {
            var partial = PyModules.Import(child);
            seen.Add(partial);
            Assert.Same(partial, PyModules.ImportAttr(root, "part"));
            Assert.Same(partial, PyModules.ImportAttr(root, "part"));
            Assert.False(source.Fields.ContainsKey("part"));
            if (seen.Count == 1) throw failure;
        }, kind: kind);

        Assert.Same(failure, Assert.Throws<PyRuntimeError>(() => PyModules.ImportAttr(root, "part")));
        Assert.False(Fixture.Cached(child));
        Assert.Throws<PyAttributeError>(() => parent.GetAttr("part"));
        var completed = PyModules.ImportAttr(root, "part");
        Assert.Equal(2, seen.Count);
        Assert.NotSame(seen[0], seen[1]);
        Assert.Same(seen[1], completed);
        Assert.Same(completed, parent.GetAttr("part"));
        var marker = new object();
        parent.SetAttr("part", marker);
        Assert.Same(marker, PyModules.ImportAttr(root, "part"));
        Assert.Same(completed, PyModules.Import(child));
        Assert.Same(marker, parent.GetAttr("part"));
    }

    [Fact]
    public void OldInstanceAndAlreadyPublishedMarkerDoNotRedirectTheCurrentParent()
    {
        string root = Fixture.Unique(), child = root + ".part";
        PyModules.RegisterInstanceSourceLocated(root, root, "__init__.py", 1,
            Fixture.Location(root, true), true, _ => { });
        var old = PyModuleInstances.Create(root);
        PyModuleInstances.Execute(old);
        old.SetAttr("part", "old");
        var live = PyModules.Import(root);
        Assert.NotSame(old, live);
        _ = new Fixture(child, false, () =>
        {
            Assert.Same(PyModules.Import(child), PyModules.ImportAttr(root, "part"));
            Assert.Throws<PyAttributeError>(() => live.GetAttr("part"));
            live.SetAttr("part", PyNone.Instance);
            Assert.Same(PyNone.Instance, PyModules.ImportAttr(root, "part"));
            Assert.Equal("old", old.GetAttr("part"));
        });
        var completed = PyModules.Import(child);
        Assert.Same(completed, live.GetAttr("part"));
        Assert.Equal("old", old.GetAttr("part"));
    }

    [Fact]
    public void ChildOwnedWriteSurvivesFailureAndUnrelatedMissingStillFails()
    {
        string root = Fixture.Unique(), child = root + ".part";
        _ = new Fixture(root, true);
        var parent = PyModules.Import(root);
        var sentinel = new object();
        var failure = new PyValueError("unexpected body");
        _ = new Fixture(child, false, () =>
        {
            parent.SetAttr("part", sentinel);
            Assert.Same(sentinel, PyModules.ImportAttr(root, "part"));
            throw failure;
        });
        Assert.Same(failure, Assert.Throws<PyValueError>(() => PyModules.ImportAttr(root, "part")));
        Assert.Same(sentinel, parent.GetAttr("part"));
        Assert.False(Fixture.Cached(child));
        Assert.Throws<PyImportError>(() => PyModules.ImportAttr(root, "missing"));
    }

    [Fact]
    public void ParentAttributeWinsWithoutStartingRegisteredChild()
    {
        string root = Fixture.Unique(), child = root + ".part";
        _ = new Fixture(root, true);
        var parent = PyModules.Import(root);
        parent.SetAttr("part", PyNone.Instance);
        int runs = 0;
        _ = new Fixture(child, false, () => runs++);
        Assert.Same(PyNone.Instance, PyModules.ImportAttr(root, "part"));
        Assert.False(Fixture.Cached(child));
        Assert.Equal(0, runs);
        var completed = PyModules.Import(child);
        Assert.Same(completed, PyModules.ImportAttr(root, "part"));
        Assert.Same(completed, parent.GetAttr("part"));
        Assert.Equal(1, runs);
    }

    private sealed class Provider : IPyModuleProvider
    {
        public bool Owns(string name) => false;
        public object? SystemAttribute(string name) => null;
        public PyModule Import(string name) => throw new InvalidOperationException();
        public void Registered(string name) { }
        public void Initializing(PyModule module) { }
        public void Failed(string name) { }
    }

    [Theory]
    [InlineData(false, true)]
    [InlineData(true, false)]
    public void ProviderAndNonPackageKeepExistingSetterPath(bool providerMode, bool nonPackage)
    {
        var provider = new Provider();
        if (providerMode) PyProvider.Install(provider);
        try
        {
            string root = Fixture.Unique(), child = root + ".part";
            var source = new Fixture(root, !nonPackage, kind: 0);
            _ = new Fixture(child, false, () =>
            {
                var partial = PyModules.ImportAttr(root, "part");
                Assert.Same(partial, source.Fields["part"]);
            }, kind: 0);
            Assert.Same(PyModules.Import(child), source.Fields["part"]);
        }
        finally { if (providerMode) PyProvider.Remove(provider); }
    }
}

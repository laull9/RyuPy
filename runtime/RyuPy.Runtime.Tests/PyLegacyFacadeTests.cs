// 包的真实首次写入顺序与编译图顺序不同；挂接、重绑定、缺项均经模块 setter 观察。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyLegacyFacadeTests
{
    [Fact]
    public void PackagePublishesOnlyBoundKeysInFirstInsertionOrder()
    {
        string source = SourceImportFixture.Unique(), target = SourceImportFixture.Unique();
        var writes = new List<(string, object?)>();
        object current = new();
        _ = new SourceImportFixture(source + ".later", false);
        _ = new SourceImportFixture(source + ".child", false);
        _ = new SourceImportFixture(source, true, () =>
        {
            var module = (PyModule)PyModules.OpenFacade(source);
            module.SetAttr("z", 1L);
            PyModules.Import(source + ".child");
            module.SetAttr("_hidden", 2L);
            module.SetAttr("a", PyNone.Instance);
            module.SetAttr("z", current);
        });
        PyModules.RegisterSourceLocated(target, "", "main.py", 1, SourceImportFixture.Location(target, false),
            false, false, () => PyModules.ImportStar(target, source, "", false, ["a", "child", "later", "z"]),
            key => throw new PyAttributeError(key), (_, key, value) => writes.Add((key, value)));
        PyModules.Import(target);
        Assert.Equal(["z", "child", "a"], writes.Select(pair => pair.Item1).ToArray());
        Assert.Same(current, writes[0].Item2);
        Assert.Same(PyModules.Import(source + ".child"), writes[1].Item2);
        Assert.Same(PyNone.Instance, writes[2].Item2);
        Assert.False(SourceImportFixture.Cached(source + ".later"));
    }

    [Fact]
    public void NestedPackagePreservesChildInsertionAndOnlyForwardsTheOriginalSnapshot()
    {
        string outer = SourceImportFixture.Unique(), inner = outer + ".inner", target = SourceImportFixture.Unique();
        var writes = new List<(string, object?)>();
        object first = new(), replacement = new();
        _ = new SourceImportFixture(inner + ".late", false);
        _ = new SourceImportFixture(inner, true, () =>
        {
            var child = (PyModule)PyModules.OpenFacade(inner);
            child.SetAttr("z", first);
            child.SetAttr("a", PyNone.Instance);
        });
        _ = new SourceImportFixture(outer, true, () =>
        {
            var owner = (PyModule)PyModules.OpenFacade(outer);
            PyModules.ImportStar(outer, inner, "", false, ["a", "late", "z"]);
            owner.SetAttr("a", replacement);
        });
        PyModules.Import(outer);
        Assert.False(SourceImportFixture.Cached(inner + ".late"));
        PyModules.Import(inner + ".late");
        PyModules.Import(inner).SetAttr("z", replacement);
        PyModules.RegisterSourceLocated(target, "", "main.py", 1, SourceImportFixture.Location(target, false),
            false, false, () => PyModules.ImportStar(target, outer, "", false, ["a", "inner", "late", "z"]),
            key => throw new PyAttributeError(key), (_, key, value) => writes.Add((key, value)));
        PyModules.Import(target);
        Assert.Equal(["inner", "z", "a"], writes.Select(pair => pair.Item1).ToArray());
        Assert.Same(PyModules.Import(inner), writes[0].Item2);
        Assert.Same(first, writes[1].Item2);
        Assert.Same(replacement, writes[2].Item2);
    }

    [Fact]
    public void MissingPublishedKeyRejectsBeforeAnyWrites()
    {
        string source = SourceImportFixture.Unique(), target = SourceImportFixture.Unique();
        var module = new SourceImportFixture(source, true, () =>
        {
            var owner = (PyModule)PyModules.OpenFacade(source);
            owner.SetAttr("a", 1L);
            owner.SetAttr("b", 2L);
        });
        PyModules.Import(source);
        module.Fields.Remove("b");
        int writes = 0;
        PyModules.RegisterSourceLocated(target, "", "main.py", 1, SourceImportFixture.Location(target, false),
            false, false, () => PyModules.ImportStar(target, source, "", false, ["a", "b"]),
            key => throw new PyAttributeError(key), (_, _, _) => writes++);
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(target));
        Assert.Equal(0, writes);
    }
}

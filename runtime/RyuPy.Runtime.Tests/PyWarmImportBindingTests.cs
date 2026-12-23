// 已完成子模块在缓存中，不等于当前父包仍有相应属性。旧注册与重登记均不分享新资格。
using RyuPy.Runtime;
using Xunit;
using Fixture = RyuPy.Runtime.Tests.SourceImportFixture;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyWarmImportBindingTests
{
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void ActualCachedHardSourceCanBindWithoutRepublishing(bool package)
    {
        string root = Fixture.Unique(), key = root + ".leaf"; int runs = 0;
        var source = new Fixture(root, true); var target = new Fixture(key, package, () => runs++);
        PyModules.BindWarmSourceChild(root, key, source.Init, target.Init);
        var parent = PyModules.Import(root); var child = PyModules.Import(key);
        Assert.Same(child, parent.GetAttr("leaf")); source.Fields.Remove("leaf");
        source.Reads.Clear();
        Assert.Same(child, PyModules.ImportAttr(root, "leaf")); Assert.Equal(1, runs);
        Assert.False(source.Fields.ContainsKey("leaf"));
        Assert.Equal(new[] { "leaf", "__name__" }, source.Reads);
        parent.SetAttr("leaf", PyNone.Instance);
        Assert.Same(PyNone.Instance, PyModules.ImportAttr(root, "leaf"));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void SameLocationReregistrationHasNoAuthorityOverCachedObjects(bool replaceParent)
    {
        string root = Fixture.Unique(), key = root + ".leaf";
        var original = new Fixture(root, true); var target = new Fixture(key, false);
        PyModules.BindWarmSourceChild(root, key, original.Init, target.Init);
        var parent = PyModules.Import(root); var child = PyModules.Import(key);
        original.Fields.Remove("leaf");
        _ = new Fixture(replaceParent ? root : key, replaceParent);
        Assert.Same(child, PyModules.ImportAttr(root, "leaf"));
        Assert.Same(child, parent.GetAttr("leaf"));
    }

    [Fact]
    public void RenamedPublicOwnerDoesNotUseCanonicalWarmProof()
    {
        string root = Fixture.Unique(), key = root + ".leaf";
        var source = new Fixture(root, true); var target = new Fixture(key, false);
        PyModules.BindWarmSourceChild(root, key, source.Init, target.Init);
        var parent = PyModules.Import(root); var child = PyModules.Import(key);
        source.Fields.Remove("leaf"); parent.SetAttr("__name__", "changed");
        Assert.Same(child, PyModules.ImportAttr(root, "leaf"));
        Assert.Same(child, parent.GetAttr("leaf")); // 未授权的旧路径，不计作 CP 兼容正例。
    }

    [Fact]
    public void LocationlessChildrenKeepLegacyBinding()
    {
        string root = Fixture.Unique(), key = root + ".leaf";
        var source = new Fixture(root, true); _ = new Fixture(key, false, kind: 0);
        var parent = PyModules.Import(root); var child = PyModules.Import(key); source.Fields.Remove("leaf");
        Assert.Same(child, PyModules.ImportAttr(root, "leaf")); Assert.Same(child, parent.GetAttr("leaf"));
    }
}

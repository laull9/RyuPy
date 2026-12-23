// 不向普通包提供字典替身；只查正在执行的本次源码包和未被遮蔽的规范内建。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLegacyPackageGuardTests
{
    [Fact]
    public void OnlyActivePackageSlotsCountAndUnexpectedFailuresPropagate()
    {
        string owner = SourceImportFixture.Unique();
        bool Present(string key) => PyModules.PackageKeyGuard(owner, key, false);
        SourceImportFixture? fixture = null;
        fixture = new SourceImportFixture(owner, true, () =>
        {
            Assert.False(Present("key"));
            Assert.True(PyModules.PackageKeyGuard(owner, "key", true));
            Assert.False(Present("len")); // 没有内建回退
            foreach (object value in new object[] { 0L, false, PyNone.Instance })
            {
                fixture!.Fields["key"] = value;
                Assert.True(Present("key"));
            }
            fixture!.Fields["key"] = PyUnbound.Instance;
            Assert.False(Present("key"));
            var failed = new PyValueError("getter failed");
            fixture.Getter = name => name == "key" ? throw failed : fixture.Read(name);
            Assert.Same(failed, Assert.Throws<PyValueError>(() => Present("key")));
            foreach (string key in new[] { "__doc__", "__spec__", "a.b", "1", "" })
                Assert.Throws<PyNotImplementedError>(() => Present(key));
        });
        Assert.Throws<PyNotImplementedError>(() => Present("key"));
        PyModules.Import(owner);
        Assert.Throws<PyNotImplementedError>(() => Present("key"));
        string plain = SourceImportFixture.Unique();
        _ = new SourceImportFixture(plain, false, () =>
            Assert.Throws<PyNotImplementedError>(() => PyModules.PackageKeyGuard(plain, "x", false)));
        PyModules.Import(plain);
    }

    [Fact]
    public void ChangedDefaultAndDynamicShadowMustNeverFallBackToTheStaticPlan()
    {
        string owner = SourceImportFixture.Unique();
        _ = new SourceImportFixture(owner, true, () =>
        {
            bool Run() => PyModules.PackageKeyGuard(owner, "key", false);
            var defaults = PyModuleBuiltins.Default;
            object? original = defaults.Get("globals");
            try
            {
                Assert.False(Run());
                defaults.Set("globals", PyNone.Instance);
                Assert.Throws<PyNotImplementedError>(() => Run());
                defaults.Delete("globals");
                Assert.Throws<PyNotImplementedError>(() => Run());
            }
            finally { defaults.Set("globals", original); }
            Assert.False(Run());
            PyModules.SetDynamic(PyModules.Import(owner), "globals", PyNone.Instance);
            Assert.Throws<PyNotImplementedError>(() => Run());
        });
        PyModules.Import(owner);
    }
}

public partial class PyTraceStateArtifactTests
{
    [Fact]
    public void PackageGuardHasOneExactColdSignature()
    {
        string signature = Assert.Single(PublicAbi(typeof(PyModules).Assembly.Location),
            s => s.StartsWith("M:RyuPy.Runtime.PyModules:PackageKeyGuard:", StringComparison.Ordinal));
        Assert.Equal("M:RyuPy.Runtime.PyModules:PackageKeyGuard:150:[0;0;3](String,String,Boolean)->Boolean:", signature);
    }
}

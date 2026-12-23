// 外部 __hash__ 结果只读真实整数载荷，仍保留原代理身份和异常边界。
using RyuPy.Runtime;

namespace RyuPy.CPython.Tests;

public partial class CPythonClassBridgeTests
{
    private static long ReadOracleHash(object? value) =>
        value is IPyForeignObject external ? (long)external.ReadScalar("exact_int") : (long)value!;

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void ManagedHashAcceptsForeignIntegerWithoutConversion(bool wrapped)
    {
        RequireHost();
        var module = Bootstrap.Host.Import("bridge_fixture.hash_result");
        object? result = null;
        int calls = 0;
        var owner = new PyClass("HashOwner");
        owner.SetAttr("__hash__", ReentryFunction("__hash__", ["self"], _ => { calls++; return result; }));
        PyOps.FinalizeOrdinaryClass(owner);
        var key = new PyInstance(owner);
        for (int i = 0; i < 8; i++)
        {
            result = SuperCall(module.GetAttr("sample"), (long)i, wrapped);
            if (wrapped || i != 1) Assert.IsAssignableFrom<IPyForeignObject>(result);
            long expected = ReadOracleHash(SuperCall(module.GetAttr("oracle"), result));
            Assert.Equal(expected, PyHash.Of(key));
            Assert.Equal(i + 1, calls);
            Assert.Same(result, SuperCall(module.GetAttr("echo"), result));
        }
        Assert.Equal(0L, SuperCall(module.GetAttr("calls")));
    }

    [Fact]
    public void ManagedHashRejectsForeignPretenderWithoutInspectingProtocols()
    {
        RequireHost();
        var module = Bootstrap.Host.Import("bridge_fixture.hash_result");
        var fake = SuperCall(module.GetAttr("Pretender"));
        var owner = new PyClass("BadHash");
        owner.SetAttr("__hash__", ReentryFunction("__hash__", ["self"], _ => fake));
        PyOps.FinalizeOrdinaryClass(owner);
        var error = Assert.Throws<PyTypeError>(() => PyHash.Of(new PyInstance(owner)));
        Assert.Equal("__hash__ method should return an integer", error.Message);
        Assert.Same(fake, SuperCall(module.GetAttr("echo"), fake));
        Assert.Equal(0L, SuperCall(module.GetAttr("calls")));
    }

    [Fact]
    public void ManagedHashPreservesForeignDerivedIntegerIdentity()
    {
        RequireHost();
        var module = Bootstrap.Host.Import("bridge_fixture.hash_result");
        var child = Assert.IsType<PyClass>(PyOps.PrepareRuntimeDerivedClass("DerivedInteger", [module.GetAttr("Wrapped")]));
        PyOps.FinalizeOrdinaryClass(child);
        var result = Assert.IsType<PyInstance>(SuperCall(child, -1L));
        var owner = new PyClass("DerivedHashOwner");
        owner.SetAttr("__hash__", ReentryFunction("__hash__", ["self"], _ => result));
        PyOps.FinalizeOrdinaryClass(owner);
        Assert.Equal(-2L, PyHash.Of(new PyInstance(owner)));
        Assert.Same(result, SuperCall(module.GetAttr("echo"), result));
        Assert.Equal(0L, SuperCall(module.GetAttr("calls")));
    }

    [Fact]
    public void ManagedHashRejectsDisposedOwnerAndKeepsNextReadClean()
    {
        RequireHost();
        var module = Bootstrap.Host.Import("bridge_fixture.hash_result");
        var result = Assert.IsAssignableFrom<IPyForeignObject>(SuperCall(module.GetAttr("sample"), 7L, true));
        var owner = new PyClass("ReleasedResult");
        owner.SetAttr("__hash__", ReentryFunction("__hash__", ["self"], _ => result));
        PyOps.FinalizeOrdinaryClass(owner);
        var key = new PyInstance(owner);
        Assert.Equal(ReadOracleHash(SuperCall(module.GetAttr("oracle"), result)), PyHash.Of(key));
        Bootstrap.Host.ReleaseObject(result);
        var error = Assert.Throws<PyRuntimeError>(() => PyHash.Of(key));
        Assert.Contains("PythonObject", error.Message);
        result = Assert.IsAssignableFrom<IPyForeignObject>(SuperCall(module.GetAttr("sample"), 1L, true));
        Assert.Equal(-2L, PyHash.Of(key));
        Assert.Equal(0L, SuperCall(module.GetAttr("calls")));
    }
}

// 显式根类命名冷ABI：真实根类终结；未经真实编译来源的函数不获回调权。
#if NATIVE_ORDINARY_SET_NAME
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyOrdinarySetNameRootTests
{
    [Fact]
    public void NoHookStillCompletesActualOrdinaryRootWithoutReplacement()
    {
        var owner = Assert.IsType<PyClass>(PyOps.MakeClass("Owner", [], null));
        owner.SetAttr("value", 7L);
        PyOps.FinalizeOrdinarySetNameRoot(owner);
        Assert.True(owner.IsCompletedOrdinaryLexicalBase);
        var instance = Assert.IsType<PyInstance>(owner.Invoke([], [], []));
        Assert.Same(owner, instance.Class);
        Assert.Equal(7L, PyObject.GetAttr(instance, "value"));
    }

    [Fact]
    public void UnregisteredSyntheticHookCannotAcquireSourceAuthorityOrPublish()
    {
        var type = Assert.IsType<PyClass>(PyOps.MakeClass("Descriptor", [], null));
        int invoked = 0;
        type.SetAttr("__set_name__", PyNativeFunctions.CreateVariadic("unregistered", args =>
        {
            invoked++;
            return PyNone.Instance;
        }));
        PyOps.FinalizeOrdinaryClass(type);
        var raw = Assert.IsType<PyInstance>(type.Invoke([], [], []));
        var owner = Assert.IsType<PyClass>(PyOps.MakeClass("Owner", [], null));
        owner.SetAttr("field", raw);
        Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinarySetNameRoot(owner));
        Assert.Equal(0, invoked);
        Assert.False(owner.IsCompletedOrdinaryLexicalBase);
        Assert.Same(raw, owner.Attributes["field"]);
    }
}
#endif

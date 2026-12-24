// 未编译/未签发的真实规范缓存对象不能借普通字典布局获得链接权限；实际冷发布由源码端到端验证。
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyLinkedCachedDictionaryLayoutTests
{
    [Fact]
    public void ActualUnlinkedCacheStorageAndRealNamedDescriptorDoNotIssueLinkedReceipt()
    {
        var cls=(PyClass)PyOps.MakeClass("Root",[],null);
        int calls=0;
        var getter=PyNativeFunctions.Create("value",["self"],[null],1,_=>++calls);
        var descriptor=Assert.IsType<PyCachedProperty>(PyOps.CallValue(PyCachedProperty.Type,[getter],[],[]));
        Assert.False(descriptor.IsNamedOrdinaryMethod("value"));
        cls.SetAttr("value",descriptor);
        PyOps.FinalizeOrdinaryClass(cls);
        Assert.True(cls.HasSlotLayout);
        Assert.True(cls.HasInstanceDictionary);
        Assert.True(descriptor.IsNamedOrdinaryMethod("value"));
        Assert.False(descriptor.IsNamedOrdinaryMethod("alias"));
        Assert.False(cls.HasCachedDictionaryOnlyLayout);
        Assert.False(cls.VerifyCachedDictionaryOnlyLayout());
        Assert.False(cls.HasReflectedDictionaryOnlyLayout);
        var instance=new PyInstance(cls);
        object? first=PyObject.GetAttr(instance,"value");
        Assert.Same(first,PyObject.GetAttr(instance,"value"));
        Assert.Same(first,Assert.IsType<PyDict>(PyObject.GetAttr(instance,"__dict__")).Get("value"));
        Assert.Equal(1,calls);
    }
}

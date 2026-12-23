// 新 marker 只证明实际普通字典布局；独立 MI/真实实例、父边失配与未发布对象，不代替 C3 发布实物门。
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyReflectedDictionaryLayoutTests
{
    private static PyClass Ordinary(string name, PyClass? parent = null)
    {
        var cls=(PyClass)PyOps.MakeClass(name,parent is null ? [] : [parent],null);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    private static PyClass Reflected(string name, Action<PyClass>? prepare = null)
    {
        var cls=(PyClass)PyOps.MakeClass(name,[],null);
        prepare?.Invoke(cls);
        PyOps.FinalizeReflectedOrdinaryClass(cls);
        return cls;
    }

    private static PyClass Mi(string name, params object?[] parents)
    {
        var cls=(PyClass)PyOps.PrepareOrdinaryMiClass(name,parents);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void ActualDiamondAndLeafUseOneDictionaryPerInstanceWithoutCallingGetterDuringProof()
    {
        int calls=0;
        var root=Reflected("Root",cls=>cls.SetAttr("field",new PyProperty(
            PyNativeFunctions.Create("field",["self"],[null],1,_=>{calls++;return 5L;}),null)));
        var left=Ordinary("Left",root);
        var right=Ordinary("Right",root);
        var plain=Ordinary("Plain");
        var diamond=Mi("Diamond",right,left,plain);
        var leaf=Ordinary("Leaf",diamond);
        foreach (var cls in new[]{root,left,right,diamond,leaf})
        {
            Assert.True(cls.HasSlotLayout);
            Assert.True(cls.HasReflectedDictionaryOnlyLayout);
            Assert.True(cls.VerifyReflectedDictionaryOnlyLayout());
        }
        Assert.False(plain.HasReflectedDictionaryOnlyLayout);
        Assert.False(plain.VerifyReflectedDictionaryOnlyLayout());
        Assert.Equal(0,calls);
        var a=new PyInstance(leaf);var b=new PyInstance(leaf);
        var d=Assert.IsType<PyDict>(PyObject.GetAttr(a,"__dict__"));
        var other=Assert.IsType<PyDict>(PyObject.GetAttr(b,"__dict__"));
        Assert.NotSame(d,other);
        PyPic.SetAttr(401,a,"value",11L);
        Assert.Equal(11L,d.Get("value"));
        d.Set("value",23L);
        Assert.Equal(23L,PyPic.GetAttr(402,a,"value"));
        d.Set("field",99L);
        Assert.Equal(5L,PyObject.GetAttr(a,"field"));
        Assert.Equal(1,calls);
        var replacement=new PyDict();replacement.Set("value",31L);
        PyObject.SetAttr(a,"__dict__",replacement);
        Assert.Same(replacement,PyObject.GetAttr(a,"__dict__"));
        Assert.Equal(31L,PyPic.GetAttr(402,a,"value"));
        PyObject.DelAttr(a,"__dict__");
        Assert.Equal(0,Assert.IsType<PyDict>(PyObject.GetAttr(a,"__dict__")).Count);
        Assert.Equal(23L,d.Get("value"));
        Assert.Equal(31L,replacement.Get("value"));
        Assert.Equal(0,other.Count);
    }

    [Fact]
    public void ActualSlotsCachedAndContradictoryParentsNeverGetTheDictionaryOnlyMarker()
    {
        var root=Reflected("Root");
        var fixedClass=new PyClass("Fixed");fixedClass.ConfigureNativeSlots(["x"]);
        PyOps.FinalizeOrdinaryClass(fixedClass);
        var empty=new PyClass("Empty");empty.SetAttr("__slots__",new PyTuple([]));
        PyOps.FinalizeOrdinaryClass(empty);
        var cached=(PyClass)PyOps.MakeClass("Cache",[root],null);
        var getter=PyNativeFunctions.Create("g",["self"],[null],1,_=>1L);
        cached.SetAttr("cached",PyOps.CallValue(PyCachedProperty.Type,[getter],[],[]));
        PyOps.FinalizeOrdinaryClass(cached);
        foreach (var cls in new[]{fixedClass,empty,cached,Mi("MixedFixed",root,fixedClass),Mi("MixedEmpty",root,empty)})
        {
            Assert.True(cls.HasSlotLayout);
            Assert.False(cls.HasReflectedDictionaryOnlyLayout);
            Assert.False(cls.VerifyReflectedDictionaryOnlyLayout());
        }
        var duplicate=(PyClass)PyOps.PrepareOrdinaryMiClass("Duplicate",[root,root]);
        Assert.Throws<PyTypeError>(()=>PyOps.FinalizeOrdinaryClass(duplicate));
        Assert.False(duplicate.VerifyReflectedDictionaryOnlyLayout());
        Assert.False(Ordinary("Root").VerifyReflectedDictionaryOnlyLayout());
    }

    [Fact]
    public void PublicationProtectionDoesNotChangeUnlinkedMetadataAndVerifyRechecksLiveParents()
    {
        var root=Reflected("Root");
        var child=Ordinary("Child",root);
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        // 非 linked 旧反射类仍允许后置 slots 元数据，不改变真实dict；但不能消费成新图证据。
        child.SetAttr("__slots__",PyNone.Instance);
        Assert.True(child.HasReflectedDictionaryOnlyLayout);
        Assert.False(child.VerifyReflectedDictionaryOnlyLayout());
        Assert.True(child.DeleteAttr("__slots__"));
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        // 测试中模拟已经完成实际冷发布后的保护位；真实 C3 发布另有端到端验证。
        root.ProtectLinkedReflectedDictionaryLayout();
        child.ProtectLinkedReflectedDictionaryLayout();
        Assert.Throws<PyNotImplementedError>(()=>child.SetAttr("__slots__",new PyTuple([])));
        Assert.Throws<PyNotImplementedError>(()=>root.SetAttr("__getattr__",PyNone.Instance));
        Assert.Throws<PyNotImplementedError>(()=>child.SetAttr("__setattr__",PyNone.Instance));
        var fallback=PyNativeFunctions.Create("get",["self","name"],[null,null],2,a=>a[1]);
        child.SetAttr("__getattr__",fallback);
        Assert.Equal("missing",PyObject.GetAttr(new PyInstance(child),"missing"));
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        // 即使测试宿主直接绕过正常写守卫，消费时也必须从真实父和值检测失配。
        root.Attributes["__slots__"]=new PyTuple([]);
        Assert.False(child.VerifyReflectedDictionaryOnlyLayout());
        root.Attributes.Remove("__slots__");
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
    }
}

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
        // 裸MakeClass仍不能消费MI父；编译器已有延后发布合同才是实际单基后代入口。
        Assert.Throws<PyNotImplementedError>(()=>PyOps.MakeClass("LegacyLeaf",[diamond],null));
        var leaf=Mi("Leaf",diamond);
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
    [Fact]
    public void PublishedMixedFamilyRechecksActualPlainParentOnColdVersionMissAndRecovers()
    {
        var root=Reflected("Root",cls=>cls.SetAttr("read",PyNativeFunctions.Create(
            "read",["self"],[null],1,a=>PyObject.GetAttr(a[0],"value"))));
        var plain=Ordinary("Plain");
        var child=Mi("Combined",root,plain);
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        root.ProtectLinkedReflectedDictionaryLayout();
        child.ProtectLinkedReflectedDictionaryLayout();
        var old=Assert.IsType<PyInstance>(child.Invoke([],[],[]));
        PyObject.SetAttr(old,"value",11L);
        var dict=Assert.IsType<PyDict>(PyObject.GetAttr(old,"__dict__"));
        object? saved=PyObject.GetAttr(old,"read");
        Assert.Equal(11L,PyPic.GetAttr(510,old,"value"));
        Assert.Equal(11L,PyPic.CallMethod0(511,old,"read"));
        var plainInstance=new PyInstance(plain);
        PyObject.SetAttr(plainInstance,"own",17L);
        long before=PyClass.GlobalVersion;
        plain.SetAttr("__dict__",9L);
        Assert.NotEqual(before,PyClass.GlobalVersion);
        Assert.False(child.VerifyReflectedDictionaryOnlyLayout());
        const string error="linked reflected dictionary layout no longer matches actual parent protocol";
        // 当前版本重复访问、先前捕获的方法、现有字典写入口和新构造全部在原冷门拒绝。
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyObject.GetAttr(old,"value")).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyPic.GetAttr(510,old,"value")).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyObject.GetAttr(old,"read")).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyPic.CallMethod0(511,old,"read")).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyOps.CallValue(saved,[],[],[])).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyObject.SetAttr(old,"value",99L)).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>PyPic.SetAttr(512,old,"value",99L)).Message);
        Assert.Equal(error,Assert.Throws<PyNotImplementedError>(()=>child.Invoke([],[],[])).Message);
        Assert.Equal(11L,dict.Get("value"));
        // 普通父的原可变对象不被锁住，也不需要新标记；删除污染后同一个旧子实例和保存方法恢复。
        Assert.Equal(17L,PyObject.GetAttr(plainInstance,"own"));
        Assert.True(plain.DeleteAttr("__dict__"));
        Assert.True(child.VerifyReflectedDictionaryOnlyLayout());
        Assert.Same(dict,PyObject.GetAttr(old,"__dict__"));
        Assert.Equal(11L,PyOps.CallValue(saved,[],[],[]));
        var fresh=Assert.IsType<PyInstance>(child.Invoke([],[],[]));
        PyObject.SetAttr(fresh,"value",13L);
        Assert.Equal(13L,PyPic.CallMethod0(511,fresh,"read"));
        Assert.NotSame(dict,PyObject.GetAttr(fresh,"__dict__"));
        plain.SetAttr("label","ordinary");
        Assert.Equal("ordinary",PyObject.GetAttr(old,"label"));
        Assert.Equal(11L,PyPic.CallMethod0(511,old,"read"));
    }

}

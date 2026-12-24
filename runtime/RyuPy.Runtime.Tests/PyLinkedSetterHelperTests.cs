// 冻结的旧普通布局不能靠创建同名 class 或真实 setter 实例签发链接收据。
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyLinkedSetterHelperTests
{
    [Fact]
    public void UnlinkedSetterAndCacheKeepOldStorageWithoutIssuingMixedReceipt()
    {
        var helper=(PyClass)PyOps.MakeClass("Helper",[],null);
        helper.SetAttr("__set__",PyNativeFunctions.Create("__set__",["self","receiver","value"],[null,null,null],3,args=>
        {
            var receiver=Assert.IsType<PyInstance>(args[1]);
            receiver.SlotDictionary.Set("raw",args[2]);
            return null;
        }));
        PyOps.FinalizeOrdinaryClass(helper);
        Assert.True(helper.IsOrdinarySetterHelper());
        var value=Assert.IsType<PyInstance>(helper.Invoke([],[],[]));
        var owner=(PyClass)PyOps.MakeClass("Root",[],null);
        var getter=PyNativeFunctions.Create("cache",["self"],[null],1,_=>17L);
        var cache=Assert.IsType<PyCachedProperty>(PyOps.CallValue(PyCachedProperty.Type,[getter],[],[]));
        owner.SetAttr("field",value);
        owner.SetAttr("alias",value);
        owner.SetAttr("cache",cache);
        PyOps.FinalizeOrdinaryClass(owner);
        Assert.True(owner.HasSlotLayout);
        Assert.True(owner.HasInstanceDictionary);
        Assert.False(owner.HasLinkedMixedDictionaryLayout);
        Assert.False(owner.VerifyLinkedMixedDictionaryLayout());
        Assert.False(owner.HasReflectedDictionaryOnlyLayout);
        Assert.False(owner.HasCachedDictionaryOnlyLayout);
        var receiver=new PyInstance(owner);
        PyObject.SetAttr(receiver,"alias",11L);
        Assert.Equal(11L,receiver.SlotDictionary.Get("raw"));
        Assert.Equal(17L,PyObject.GetAttr(receiver,"cache"));
        Assert.Equal(17L,receiver.SlotDictionary.Get("cache"));
        Assert.Throws<PyNotImplementedError>(()=>PyOps.PublishLinkedSetterHelper(helper,"Helper","1:2"));
        Assert.Throws<PyNotImplementedError>(()=>PyOps.ConstructLinkedSetterValue(owner,"Helper","1:2"));
        helper.SetAttr("__get__",PyNativeFunctions.Create("__get__",["self","receiver","owner"],[null,null,null],3,_=>null));
        Assert.False(helper.IsOrdinarySetterHelper());
        helper.DeleteAttr("__get__");
        Assert.True(helper.IsOrdinarySetterHelper());
    }

    [Fact]
    public void ARealObjectWithFalsePendingReceiptCannotFallBackToOldCacheLayout()
    {
        var helper=(PyClass)PyOps.MakeClass("Helper",[],null);
        helper.SetAttr("__set__",PyNativeFunctions.Create("__set__",["self","receiver","value"],[null,null,null],3,_=>null));
        PyOps.FinalizeOrdinaryClass(helper);
        var value=Assert.IsType<PyInstance>(helper.Invoke([],[],[]));
        var target=(PyClass)PyOps.MakeClass("Root",[],null);
        target.SetAttr("field",value);
        var getter=PyNativeFunctions.Create("cache",["self"],[null],1,_=>7L);
        target.SetAttr("cache",PyOps.CallValue(PyCachedProperty.Type,[getter],[],[]));
        target.RecordLinkedSetter(value,helper);
        Assert.Throws<PyNotImplementedError>(()=>PyOps.FinalizeOrdinaryClass(target));
        Assert.False(target.HasLinkedMixedDictionaryLayout);
        Assert.False(target.HasCachedDictionaryOnlyLayout);
    }
}

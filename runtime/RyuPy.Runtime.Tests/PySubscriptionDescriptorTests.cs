// 真实普通下标 descriptor 冷入口的 owner、receiver、key 及 callable 身份；不扩大其他槽。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PySubscriptionDescriptorTests
{
    [Fact]
    public void ReceiverClassAndOriginalKeyReachActualGetterAndAlreadyBoundMethod()
    {
        var workerType = new PyClass("Worker");
        object?[]? received = null;
        var item = PyNativeFunctions.Create("item", ["self","key"], [null,null], 2, args =>
        { received=args; return args[1]; });
        workerType.SetAttr("item",item);
        PyOps.FinalizeOrdinaryClass(workerType);
        var worker=(PyInstance)workerType.Invoke([],[],[])!;
        var callable=PyObject.GetAttr(worker,"item");
        var descriptorType = new PyClass("Reader");
        object?[]? gets=null;
        var getter=PyNativeFunctions.Create("__get__",["self","obj","owner"],[null,null,null],3,args =>
        { gets=args; return callable; });
        descriptorType.SetAttr("__get__",getter);
        PyOps.FinalizeOrdinaryClass(descriptorType);
        var d=(PyInstance)descriptorType.Invoke([],[],[])!;
        var cls=new PyClass("Source");
        cls.SetAttr("__getitem__",d);
        PyOps.FinalizeOrdinaryClass(cls);
        var derived=(PyClass)PyOps.MakeClass("DerivedSource",[cls],null);
        PyOps.FinalizeOrdinaryClass(derived);
        object source=derived.Invoke([],[],[])!;
        PyObject.SetAttr(source,"__getitem__",PyNone.Instance);
        object marker=new();
        Assert.Same(marker,PyOps.GetItem(source,marker));
        Assert.NotNull(gets);
        Assert.Same(d,gets![0]);
        Assert.Same(source,gets[1]);
        Assert.Same(derived,gets[2]);
        Assert.NotNull(received);
        Assert.Same(worker,received![0]);
        Assert.Same(marker,received[1]);
    }
}

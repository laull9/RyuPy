// 真实同步资源特殊方法读取共享 getter；普通实例字段不能成为隐式 __get__。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyContextDescriptorTests
{
    [Fact]
    public void ReceiverAndActualDerivedClassArePassedToActualInheritedGetter()
    {
        var baseGetter = new PyClass("BaseGetter");
        object?[]? seen = null;
        object token = new();
        var method = PyNativeFunctions.Create("__get__", ["self", "obj", "owner"], [null, null, null], 3,
            args => { seen = args; return token; });
        baseGetter.SetAttr("__get__", method);
        PyOps.FinalizeOrdinaryClass(baseGetter);
        var descriptorClass = (PyClass)PyOps.MakeClass("DerivedGetter", [baseGetter], null);
        PyOps.FinalizeOrdinaryClass(descriptorClass);
        var descriptor = (PyInstance)descriptorClass.Invoke([], [], [])!;
        var root = new PyClass("Resource");
        root.SetAttr("__enter__", descriptor);
        PyOps.FinalizeOrdinaryClass(root);
        var derived = (PyClass)PyOps.MakeClass("DerivedResource", [root], null);
        PyOps.FinalizeOrdinaryClass(derived);
        var resource = (PyInstance)derived.Invoke([], [], [])!;
        PyObject.SetAttr(resource, "__enter__", PyNone.Instance);
        Assert.Same(token, PyOps.ContextMethod(resource, "__enter__"));
        Assert.NotNull(seen);
        Assert.Same(descriptor, seen![0]);
        Assert.Same(resource, seen[1]);
        Assert.Same(derived, seen[2]);
    }

    [Fact]
    public void DescriptorLookingInstanceFieldIsNotATypeSlot()
    {
        var plain = new PyClass("Plain");
        PyOps.FinalizeOrdinaryClass(plain);
        var fake = (PyInstance)plain.Invoke([], [], [])!;
        PyObject.SetAttr(fake, "__get__", PyNativeFunctions.Create("__get__", ["obj","owner"], [null,null], 2,
            _ => throw new InvalidOperationException("instance field was used as a descriptor")));
        var owner = new PyClass("Container");
        owner.SetAttr("__exit__", fake);
        PyOps.FinalizeOrdinaryClass(owner);
        object instance = owner.Invoke([], [], [])!;
        Assert.Same(fake, PyOps.ContextMethod(instance, "__exit__"));
    }
}

// 普通绑定捕获不可改写；底层函数的普通同名属性不能取代已持有的真实接收者。
#if NATIVE_BOUND_METHOD_OWNER
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyBoundMethodOwnerTests
{
    [Fact]
    public void OwnerAndFunctionSurviveForgedMetadataAndLateClassChanges()
    {
        var cls = (PyClass)PyOps.MakeClass("method", [], null);
        var first = PyNativeFunctions.Create("first", ["self"], [null], 1, a => a[0]);
        var second = PyNativeFunctions.Create("second", ["self"], [null], 1, a => a[0]);
        cls.SetAttr("work", first); PyOps.FinalizeOrdinaryClass(cls);
        var obj = cls.Invoke([], [], [])!;
        var saved = PyObject.GetAttr(obj, "work")!;
        PyObject.SetAttr(first, "__self__", "unrelated");
        PyObject.SetAttr(first, "__func__", "unrelated");
        cls.SetAttr("work", second);
        Assert.Same(obj, PyObject.GetAttr(saved, "__self__"));
        Assert.Same(first, PyObject.GetAttr(saved, "__func__"));
        Assert.Same(obj, PyOps.CallValue(saved, [], [], []));
        foreach (string key in new[]{"__self__", "__func__"})
        {
            Assert.Equal("readonly attribute", Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(saved,key,1L)).PyMessage);
            Assert.Equal("readonly attribute", Assert.Throws<PyAttributeError>(() => PyObject.DelAttr(saved,key)).PyMessage);
            Assert.Equal("unrelated", PyObject.GetAttr(first,key));
        }
        Assert.Same(second,PyObject.GetAttr(PyObject.GetAttr(obj,"work"),"__func__"));
    }

    [Fact]
    public void ClassMethodBindsDerivedClassWhileStaticFunctionIsUnbound()
    {
        var root=(PyClass)PyOps.MakeClass("Root",[],null);
        var func=PyNativeFunctions.Create("identity",["cls"],[null],1,a=>a[0]);
        root.SetAttr("factory",new PyClassMethod(func)); root.SetAttr("static",new PyStaticMethod(func));
        PyOps.FinalizeOrdinaryClass(root);
        var child=(PyClass)PyOps.MakeClass("Derived",[root],null); PyOps.FinalizeOrdinaryClass(child);
        var instance=child.Invoke([],[],[])!;
        Assert.Same(child, PyObject.GetAttr(PyObject.GetAttr(child,"factory"),"__self__"));
        Assert.Same(child, PyObject.GetAttr(PyObject.GetAttr(instance,"factory"),"__self__"));
        Assert.Same(func, PyObject.GetAttr(instance,"static"));
        Assert.Throws<PyAttributeError>(()=>PyObject.GetAttr(func,"__self__"));
    }
}
#endif

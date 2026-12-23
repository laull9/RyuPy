// 普通绑定捕获不可改写；底层函数的普通同名属性不能取代已持有的真实接收者。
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
    [Fact]
    public void RootClassDescriptorKeepsCurrentOwnerGuardAndFunctionDictionary()
    {
        var fn=PyNativeFunctions.Create("m",["self"],[null],1,a=>a[0]);
        var cls=new PyClass("Owner"); cls.SetAttr("m",fn); PyOps.FinalizeOrdinaryClass(cls);
        var first=new PyInstance(cls); var second=new PyInstance(cls);
        var m=PyObject.GetAttr(first,"m"); var n=PyObject.GetAttr(second,"m");
        var dictionary=Assert.IsType<PyDict>(PyObject.GetAttr(fn,"__dict__"));
        dictionary.Set("__class__","mask"); dictionary.Set("__self__","user");
        Assert.Same(PyType.Get("function"),PyObject.GetAttr(fn,"__class__"));
        Assert.Equal("user",PyObject.GetAttr(fn,"__self__"));
        Assert.Same(PyType.Get("method"),PyObject.GetAttr(m,"__class__"));
        Assert.Same(first,PyObject.GetAttr(m,"__self__"));
        Assert.Same(second,PyObject.GetAttr(n,"__self__"));
        Assert.Same(fn,PyObject.GetAttr(m,"__func__"));
        foreach (object target in new object[]{fn,m!})
        {
            Assert.Equal("__class__ assignment only supported for mutable types or ModuleType subclasses",
                Assert.Throws<PyTypeError>(()=>PyObject.SetAttr(target,"__class__",PyObject.TypeOf(target))).Message);
            Assert.Equal("__class__ must be set to a class, not 'NoneType' object",
                Assert.Throws<PyTypeError>(()=>PyObject.SetAttr(target,"__class__",PyNone.Instance)).Message);
            Assert.Equal("can't delete __class__ attribute",
                Assert.Throws<PyTypeError>(()=>PyObject.DelAttr(target,"__class__")).Message);
        }
        Assert.Equal("mask",dictionary.Get("__class__"));
        // Host 构造但没有通过现有普通接收者证据的对象不取得新增方法根或写删合同。
        var unproven=new PyBoundMethod(cls,"opaque",fn);
        Assert.NotSame(PyType.Get("method"),PyObject.GetAttr(unproven,"__class__"));
        Assert.Throws<PyAttributeError>(()=>PyObject.SetAttr(unproven,"__class__",PyType.Get("method")));
        Assert.Throws<PyAttributeError>(()=>PyObject.DelAttr(unproven,"__class__"));
    }

}

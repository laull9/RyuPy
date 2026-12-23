// 显式 constructor 的身份、深层键、不可伪造的类型及真实 callable 的错误顺序。
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public sealed class PyExplicitMethodTests
{
    private static object Make(object? f, object? target) => PyOps.CallValue(PyType.Get("method"),[f,target],[],[])!;
    [Fact]
    public void ExplicitKeysMixWithOrdinaryBindingsAndDoNotConsultReceiverHash()
    {
        var cls=new PyClass("C");
        var f=PyNativeFunctions.Create("apply",["receiver"],[null],1,a=>a[0]);
        cls.SetAttr("apply",f); cls.SetAttr("__hash__",PyNone.Instance); PyOps.FinalizeOrdinaryClass(cls);
        var a=new PyInstance(cls); var normal=PyObject.GetAttr(a,"apply")!; var bound=Make(f,a);
        Assert.Same(PyType.Get("method"),PyObject.TypeOf(bound));
        Assert.Same(a,PyObject.GetAttr(bound,"__self__")); Assert.Same(f,PyObject.GetAttr(bound,"__func__"));
        Assert.Same(a,PyOps.CallValue(bound,[],[],[]));
        Assert.True(PyHash.Equal(normal,bound)); Assert.True(PyHash.Equal(bound,normal)); Assert.Equal(PyHash.Of(bound),PyHash.Of(normal));
        var table=new PyDict();table.Set(normal,1L);table.Set(bound,2L); Assert.Equal(1,table.Count);
        Assert.Equal("readonly attribute",Assert.Throws<PyAttributeError>(()=>PyObject.SetAttr(bound,"__self__",normal)).Message);
        Assert.False((bool)PyOps.CallBuiltin("isinstance",[new PyInstance(new PyClass("method")),PyType.Get("method")],[],[])!);
    }
    [Fact]
    public void NestedWrappersKeepEachPairAndTheInnerCallDoesNotReadForeignState()
    {
        var receiver=new PyList();var fn=PyNativeFunctions.Create("f",["self"],[null],1,a=>a[0]);
        object x=Make(fn,receiver), y=Make(fn,receiver);
        for(int i=0;i<2048;i++){x=Make(x,receiver);y=Make(y,receiver);}
        Assert.True(PyHash.Equal(x,y));Assert.Equal(PyHash.Of(x),PyHash.Of(y));
        Assert.Throws<PyTypeError>(()=>PyOps.CallValue(x,[],[],[]));
        var foreign=new PyForeignModuleStateTests.ForeignModule();
        Assert.Throws<PyNotImplementedError>(()=>Make(fn,foreign));
        Assert.Throws<PyNotImplementedError>(()=>Make(foreign,receiver));
        Assert.Equal("first argument must be callable",Assert.Throws<PyTypeError>(()=>Make(3L,PyNone.Instance)).Message);
        Assert.Equal("instance must not be None",Assert.Throws<PyTypeError>(()=>Make(fn,PyNone.Instance)).Message);
    }
}

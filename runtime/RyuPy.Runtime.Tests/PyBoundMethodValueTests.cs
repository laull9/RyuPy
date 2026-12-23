// Python 的键相等不要求两个包装器同一，也不应调用接收者的可变 hash/eq 协议。
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public sealed class PyBoundMethodValueTests
{
    [Fact]
    public void AliasesWithSameCapturedPairStayOneKeyWhileDifferentReceiverOrFunctionDoesNot()
    {
        var cls=new PyClass("Source");
        var f=PyNativeFunctions.Create("f",["self"],[null],1,a=>a[0]);
        var g=PyNativeFunctions.Create("f",["self"],[null],1,a=>a[0]);
        cls.SetAttr("f",f); cls.SetAttr("alias",f); cls.SetAttr("__hash__",PyNone.Instance);
        PyOps.FinalizeOrdinaryClass(cls);
        var x=cls.Invoke([],[],[])!; var y=cls.Invoke([],[],[])!;
        var a=PyObject.GetAttr(x,"f")!; var b=PyObject.GetAttr(x,"alias")!;
        Assert.NotSame(a,b); Assert.True(PyHash.Equal(a,b)); Assert.Equal(PyHash.Of(a),PyHash.Of(b));
        Assert.NotEqual(PyHash.Of(f),-1L);
        var d=new PyDict(); d.Set(a,"old"); d.Set(b,"updated"); d.Set(PyObject.GetAttr(y,"f")!,"other");
        Assert.Equal(2,d.Count); Assert.Equal("updated",d.Get(a));
        cls.SetAttr("f",g); PyObject.SetAttr(f,"__self__",y);
        Assert.False(PyHash.Equal(a,PyObject.GetAttr(x,"f")));
        Assert.Equal("updated",d.Get(PyObject.GetAttr(x,"alias")!));
        Assert.Equal("other",d.Get(PyObject.GetAttr(y,"alias")!));
    }

    [Fact]
    public void DifferentBindingOwnerIsNotPartOfTheKeyAndRawCallableCarrierKeepsItsPriorContract()
    {
        var a=new PyClass("A"); var b=new PyClass("B"); var x=new PyInstance(a);
        var f=PyNativeFunctions.Create("m",["self"],[null],1,args=>args[0]);
        var left=new PyBoundMethod(a,x,f); var right=new PyBoundMethod(b,x,f);
        Assert.True(PyHash.Equal(left,right)); Assert.Equal(PyHash.Of(left),PyHash.Of(right));
        var c=new PyInstance(b);
        Assert.False(PyHash.Equal(new PyBoundMethod(a,x,c),new PyBoundMethod(a,x,c)));
        var nullSelfA=new PyBoundMethod(a,null,f); var nullSelfB=new PyBoundMethod(a,null,f);
        Assert.False(PyHash.Equal(nullSelfA,nullSelfB));
    }
}

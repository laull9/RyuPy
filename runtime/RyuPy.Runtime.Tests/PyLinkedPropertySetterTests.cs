// 真实原生property accessor固定此前描述符，非pending普通类不得借新入口获取权限。
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyLinkedPropertySetterTests
{
    [Fact]
    public void CanonicalAccessorCopiesActualGetterAndRetainsEarlierProperty()
    {
        var getter=PyNativeFunctions.Create("value",["self"],[null],1,_=>3L);
        var setter=PyNativeFunctions.Create("value",["self","value"],[null,null],2,_=>null);
        var next=PyNativeFunctions.Create("value",["self","value"],[null,null],2,_=>null);
        var prior=Assert.IsType<PyProperty>(PyOps.CallValue(PyOps.BuiltinFunction("property"),[getter],[],[]));
        var bound=Assert.IsType<PyBuiltinMethod>(prior.GetAccessor("setter"));
        Assert.Same(prior,bound.GetMetadata("__self__"));
        var first=Assert.IsType<PyProperty>(PyOps.CallValue(bound,[setter],[],[]));
        var second=Assert.IsType<PyProperty>(PyOps.CallValue(first.GetAccessor("setter"),[next],[],[]));
        Assert.NotSame(prior,first);
        Assert.NotSame(first,second);
        Assert.Same(getter,prior.Getter);
        Assert.Same(getter,first.Getter);
        Assert.Same(getter,second.Getter);
        Assert.Null(prior.Setter);
        Assert.Same(setter,first.Setter);
        Assert.Same(next,second.Setter);
        Assert.Null(second.Deleter);
        var owner=(PyClass)PyOps.MakeClass("Root",[],null);
        owner.SetAttr("value",prior);
        PyOps.FinalizeOrdinaryClass(owner);
        Assert.Throws<PyNotImplementedError>(()=>PyOps.CaptureLinkedPropertySetter(owner,"value"));
    }
}

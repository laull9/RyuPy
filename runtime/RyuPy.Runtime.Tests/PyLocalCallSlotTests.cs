// 局部原生 __call__ 的冷协议门：先看是否有槽，再绑定。不可证明的描述符形态绝不能试调。
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyLocalCallSlotTests
{
    private static bool Callable(object? o) => (bool)PyOps.CallBuiltin("callable", [o], [], [])!;
    private static PyFunction Fn(string name, PyCall body) =>
        new(name, PySignature.Create(name, ["self"], ["pos"], ["0"]), body, []);

    [Fact]
    public void PredicateTracksInheritedRawSlotWithoutInvokingIt()
    {
        var a = new PyClass("Root");
        var b = new PyClass("Child") { BaseClass = a };
        var item = new PyInstance(b);
        var saved = Fn("original", (_,args,_,_) => args[0]);
        PyObject.SetAttr(item,"__call__",saved);
        Assert.False(Callable(item));
        int n=0;
        a.SetAttr("__call__",new PyProperty(Fn("factory",(_,args,_,_) =>
        {
            Assert.Same(item,args[0]); n++; return new PyBoundMethod(a,item,saved);
        })));
        Assert.True(Callable(item)); Assert.Equal(0,n);
        Assert.Same(item,PyOps.CallValue(item,[],[],[])); Assert.Equal(1,n);
        b.SetAttr("__call__",PyNone.Instance);
        Assert.True(Callable(item)); Assert.Throws<PyTypeError>(()=>PyOps.CallValue(item,[],[],[]));
        b.DeleteAttr("__call__"); Assert.Same(item,PyOps.CallValue(item,[],[],[]));
        a.DeleteAttr("__call__"); Assert.False(Callable(item));
    }

    [Fact]
    public void UnsupportedNestedDescriptorGetterIsNotInvokedAndStackIsRestored()
    {
        var nested=new PyClass("Descriptor");
        var accessor=new PyClass("CallableGetter");
        bool ran=false;
        accessor.SetAttr("__call__",Fn("hook",(_,_,_,_)=> {ran=true; return PyNone.Instance;}));
        nested.SetAttr("__get__",new PyInstance(accessor));
        var host=new PyClass("Host");
        var value=new PyInstance(host);
        host.SetAttr("__call__",new PyInstance(nested));
        Assert.True(Callable(value));
        Assert.Throws<PyNotImplementedError>(()=>PyOps.CallValue(value,[],[],[]));
        Assert.False(ran);
        host.SetAttr("__call__",value);
        Assert.Throws<PyRecursionError>(()=>PyOps.CallValue(value,[],[],[]));
        host.SetAttr("__call__",Fn("id",(_,a,_,_)=>a[0]));
        Assert.Same(value,PyOps.CallValue(value,[],[],[]));
    }
}

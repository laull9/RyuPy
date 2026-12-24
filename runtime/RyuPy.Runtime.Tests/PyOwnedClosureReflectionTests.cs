// 实例公开cell只认真实定义工厂的同源码/同State收据；失败、重新导入、手动实例与旧ABI各自独立。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyOwnedClosureReflectionTests
{
    private static PySignature Signature(object code,string name,string[] names)
    {
        var sig=PySignature.Create(name,[],[],[]);
        PyOps.FunctionDefinitionWithSource(sig,name,1,code);
        PyOps.FunctionOwnedClosureLayout(sig,code,names);
        return sig;
    }
    private static PyTuple Cells(PyFunction fn)=>Assert.IsType<PyTuple>(PyObject.GetAttr(fn,"__closure__"));
    private static object? Call(PyFunction f)=>PyOps.CallValue(f,[],[],[]);

    [Fact]
    public void RealOwnedDefinitionsExposeOnlyTheirOwnSharedAndOldCells()
    {
        string n="owned_cell_"+Guid.NewGuid().ToString("N");
        object code=PyTraceback.CreateCodeSource(n,"owned.py",null);
        var sig=Signature(code,"first",["z","a"]);
        var peerSig=Signature(code,"peer",["a","z"]);
        var zeroSig=Signature(code,"zero",[]);
        var outerSig=Signature(code,"outer",[]);
        object anotherCode=PyTraceback.CreateCodeSource(n,"owned.py",null);
        var differentSource=Signature(anotherCode,"first",["z","a"]);
        var values=new List<(object Context,PyFunction First,PyFunction Peer,PyFunction Zero,PyFunction Child)>();
        bool fail=true;
        PyModules.RegisterInstanceSourceLocated(n,"","owned.py",1,"/virtual/owned.py",false,ctx=>
        {
            var origin=PyTraceback.CreateModuleExecutionSourceWithCode(code,ctx);
            long frame=PyTraceback.PushFrameWithOrigin("owned.py","<module>",origin);
            try
            {
                object?[] a=["A"],z=["Z"];
                PyOwnedCall firstBody=(_,fn,_,_,_)=>PyOps.CellGetFree(fn.Env!,1,"a");
                var captured=PyModuleInstances.CaptureDefinitionContext(ctx);
                var first=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(captured,"first",sig,firstBody,[],false,[z,a]);
                var peer=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(captured,"peer",peerSig,
                    (_,fn,_,_,_)=>PyOps.CellGetFree(fn.Env!,0,"a"),[],false,[a,z]);
                var zero=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(captured,"zero",zeroSig,
                    (_,_,_,_,_)=>PyNone.Instance,[],false,null);
                // 真正的函数调用帧也可签发共享cell；不假设调用者就是ModuleMain。
                var outer=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(captured,"outer",outerSig,(owned,self,_,_,_)=>
                {
                    long nestedFrame=PyTraceback.PushFrameWithOrigin("owned.py","outer",self);
                    try {
                        return PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(
                            PyModuleInstances.CaptureDefinitionContext(owned),"peer",peerSig,
                            (_,fn,_,_,_)=>PyOps.CellGetFree(fn.Env!,0,"a"),[],false,[a,z]);
                    } finally {PyTraceback.PopTo(nestedFrame);}
                },[],false,null);
                var child=Assert.IsType<PyFunction>(Call(outer));
                Assert.Same(PyNone.Instance,PyObject.GetAttr(outer,"__closure__"));
                // 捕获builtins重绑可产生不同Context，但本次真实模块State仍相同。
                PyModuleInstances.StoreName(ctx,"__builtins__",new PyDict());
                var reboundContext=PyModuleInstances.CaptureDefinitionContext(ctx);
                Assert.NotSame(ctx,reboundContext);
                var rebound=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(reboundContext,"first",sig,
                    firstBody,[],false,[z,a]);
                Assert.Same(Cells(first).Items[0],Cells(rebound).Items[0]);
                // 相同实际签名但不是新ABI创建，不授予旧实例。
                var unsigned=PyModuleInstances.CreateOwnedFunction(captured,"first",sig,firstBody,[],false,[z,a]);
                Assert.Equal("A",Call(unsigned));
                Assert.Throws<PyNotImplementedError>(()=>Cells(unsigned));
                // 同名同文件的另一真实源码对象和旧State均不能冒领当前定义点。
                var wrongSource=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(captured,"first",
                    differentSource,firstBody,[],false,[z,a]);
                Assert.Equal("A",Call(wrongSource));
                Assert.Throws<PyNotImplementedError>(()=>Cells(wrongSource));
                if(values.Count>0)
                {
                    var wrongState=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(values[0].Context,
                        "first",sig,firstBody,[],false,[z,a]);
                    Assert.Equal("A",Call(wrongState));
                    Assert.Throws<PyNotImplementedError>(()=>Cells(wrongState));
                }
                var badZero=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(captured,"zero",zeroSig,
                    (_,_,_,_,_)=>PyNone.Instance,[],false,[]);
                Assert.Throws<PyRuntimeError>(()=>PyObject.GetAttr(badZero,"__closure__"));
                values.Add((captured,first,peer,zero,child));
                PyModuleInstances.StoreName(ctx,"first",first);
                if(fail){fail=false;throw new PyValueError("retry");}
            }
            finally {PyTraceback.PopTo(frame);}
        });
        Assert.Throws<PyValueError>(()=>PyModules.Import(n));
        var current=PyModules.Import(n);
        Assert.Equal(2,values.Count);
        var old=values[0];var fresh=values[1];
        var oldCells=Cells(old.First);
        var freshCells=Cells(fresh.First);
        Assert.Same(oldCells,Cells(old.First));
        Assert.Same(oldCells.Items[0],Cells(old.Peer).Items[0]);
        Assert.Same(oldCells.Items[0],Cells(old.Child).Items[0]);
        Assert.NotSame(oldCells.Items[0],freshCells.Items[0]);
        Assert.Equal("A",PyObject.GetAttr(oldCells.Items[0],"cell_contents"));
        Assert.Same(PyNone.Instance,PyObject.GetAttr(old.Zero,"__closure__"));
        Assert.Same(PyNone.Instance,PyObject.GetAttr(fresh.Zero,"__closure__"));
        PyObject.SetAttr(oldCells.Items[0],"cell_contents","aged");
        Assert.Equal("aged",Call(old.First));Assert.Equal("aged",Call(old.Peer));Assert.Equal("aged",Call(old.Child));
        Assert.Equal("A",Call(fresh.First));
        PyObject.DelAttr(oldCells.Items[0],"cell_contents");
        Assert.Throws<PyNameError>(()=>Call(old.Peer));
        PyObject.SetAttr(oldCells.Items[0],"cell_contents","restored");
        Assert.Equal("restored",Call(old.Child));
        Assert.Throws<PyAttributeError>(()=>PyObject.SetAttr(old.First,"__closure__",PyNone.Instance));
        Assert.Throws<PyAttributeError>(()=>PyObject.DelAttr(old.First,"__closure__"));
        // 主动分离实例和原地再执行仍是真正定义点；不是当前已提交类域收据。
        var detached=PyModuleInstances.Create(n);
        PyModuleInstances.Execute(detached);
        PyModuleInstances.Execute(current);
        Assert.Equal(4,values.Count);
        Assert.NotSame(Cells(values[2].First).Items[0],Cells(values[3].First).Items[0]);
        Assert.Equal("restored",Call(old.First));
        // 没有任何真实调用帧时，即使使用旧真实State和签名也不签发。
        var absent=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(old.Context,"first",sig,
            (_,fn,_,_,_)=>PyOps.CellGetFree(fn.Env!,1,"a"),[],false,[new object?[]{"Z"},new object?[]{"A"}]);
        Assert.Equal("A",Call(absent));
        Assert.Throws<PyNotImplementedError>(()=>Cells(absent));
    }

    [Fact]
    public void LayoutRequiresActualInstanceLexicalSourceAndDoesNotCertifyArbitraryFunction()
    {
        object code=PyTraceback.CreateCodeSource("owner","owner.py",null);
        var synthetic=PySignature.Create("synthetic",[],[],[]);
        PyOps.FunctionDefinitionWithSource(synthetic,null,0,code);
        Assert.Throws<PyRuntimeError>(()=>PyOps.FunctionOwnedClosureLayout(synthetic,code,[]));
        var sig=Signature(code,"f",[]);
        var another=PyTraceback.CreateCodeSource("owner","owner.py",null);
        Assert.Throws<PyRuntimeError>(()=>PyOps.FunctionOwnedClosureLayout(sig,another,[]));
        var fake=new PyFunction("f",sig,(_,_,_,_)=>null,[]);
        Assert.Throws<PyNotImplementedError>(()=>PyObject.GetAttr(fake,"__closure__"));
        var state=new PyModuleInstanceState(null);
        var context=new PyModuleExecutionContext(state,PyModuleBuiltins.Default);
        var origin=PyTraceback.CreateModuleExecutionSourceWithCode(code,context);
        long frame=PyTraceback.PushFrameWithOrigin("owner.py","<module>",origin);
        try
        {
            var unknown=PyModuleInstances.CreateOwnedFunctionWithClosureReceipt(context,"f",sig,
                (_,_,_,_,_)=>PyNone.Instance,[],false,null);
            Assert.Same(PyNone.Instance,Call(unknown));
            Assert.Throws<PyNotImplementedError>(()=>PyObject.GetAttr(unknown,"__closure__"));
        }
        finally {PyTraceback.PopTo(frame);}
    }
}

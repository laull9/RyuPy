#if NATIVE_COMPILE_UNITS
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PyPersistentBuiltinAliasTests
{
    [Fact]
    public void RealKeyWriteRevokesEvenSameObjectAndCopiesNeverCarryReceipt()
    {
        static void Origin(object ctx){}
        var state=new PyModuleInstanceState(new PyCompiledModuleCode("alias","","alias.py",false,Origin));
        var g=state.NativeGlobals!;
        var canonical=PyOps.BuiltinFunction("exec");
        void Issue(){g.Set("launch",canonical);g.RecordCodeCapture(state,Origin,"launch","exec",canonical);}
        bool Valid()=>g.HasCodeCapture(state,Origin,"launch","exec",canonical);
        Issue();Assert.True(Valid());
        g.Set("different",1L);Assert.True(Valid());
        Assert.Same(canonical,g.SetDefault("launch",PyNone.Instance));Assert.True(Valid());
        Assert.False(g.Copy().HasCodeCapture(state,Origin,"launch","exec",canonical));
        Assert.False(g.HasCodeCapture(new PyModuleInstanceState(null),Origin,"launch","exec",canonical));
        g.Set("launch",canonical);Assert.False(Valid());
        Issue();g.Update(new PyDict());Assert.True(Valid());g.Delete("launch");Assert.False(Valid());
        Issue();g.Set(new PyTuple([1L]),1L);Assert.False(Valid());
        g.Clear();Issue();g.Clear();Assert.False(Valid());
        Issue();g.PopLastScalar();Assert.False(Valid());
    }

    [Fact]
    public void SameStateExecutionFailureRevokesOldReceiptAndOwnerDelegateCannotBeForged()
    {
        bool fail=false;object? context=null;
        var canonical=PyOps.BuiltinFunction("exec");
        void Body(object c){
            context=c;
            if(fail)throw new PyNameError("before capture");
            PyPersistentBuiltinAlias.Store(c,Body,new PyGetattrCodeTarget(canonical,"exec",true),"launch","exec");
        }
        static void Wrong(object c){}
        const string name="persistent-code-alias-runtime-owner";
        PyModules.RegisterInstanceSourceLocated(name,"","owner.py",1L,"/virtual/owner.py",false,Body);
        var module=PyModules.Import(name);
        object old=context!;
        Assert.Same(canonical,PyGetattrCodeTarget.Take(PyPersistentBuiltinAlias.Read(old,Body,"launch","exec"),"exec"));
        Assert.Throws<PyNotImplementedError>(()=>PyPersistentBuiltinAlias.Read(old,Wrong,"launch","exec"));
        fail=true;
        Assert.Throws<PyNameError>(()=>PyModuleInstances.Execute(module));
        Assert.Same(canonical,module.GetAttr("launch"));
        Assert.Throws<PyNotImplementedError>(()=>PyGetattrCodeTarget.Take(PyPersistentBuiltinAlias.Read(old,Body,"launch","exec"),"exec"));
        fail=false;PyModuleInstances.Execute(module);
        Assert.Same(canonical,PyGetattrCodeTarget.Take(PyPersistentBuiltinAlias.Read(old,Body,"launch","exec"),"exec"));
    }
}
#endif

// 两级普通祖先均走原登记逻辑；不调用可能存在的 Python 钩子，不接受伪完成或仅同名的父。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedLineageTests
{
    private static string Unique()=>"q"+Guid.NewGuid().ToString("N");
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    private static void Register(string n,bool package,PyModuleExecute callback,string? f=null)
    {
        string name=n.Replace('.','/')+(package?"/__init__.py":".py");
        PyModules.RegisterInstanceSourceLocated(n,package?n:n[..n.LastIndexOf('.')],System.IO.Path.GetFileName(name),1,f??"/test/"+name,package,callback);
    }
    [Theory][InlineData("ok")][InlineData("active")][InlineData("active-caught")][InlineData("failed")][InlineData("fake")][InlineData("detach")]
    [InlineData("shadow")][InlineData("spec")][InlineData("path")][InlineData("later-swap")]
    public void RequiresCompletedActualAncestorsWithoutCallingHooks(string mode)
    {
        string a=Unique(),b=a+".mid",r=b+".unit",leaf=r+".leaf";var calls=new List<string>();
        string tape=$"{a},{b}/p|{r}|{leaf}!x~saved;m|{leaf}|";
        Register(a,true,c=>{calls.Add("a");PyModuleInstances.StoreName(c,"__getattr__",17L);});
        Register(b,true,c=>{
            calls.Add("b");
            if(mode=="active")PyModules.Import(r);
            if(mode=="active-caught")try{PyModules.Import(r);}catch(PyNotImplementedError){}
            if(mode=="failed")throw new PyValueError("parent");
            if(mode=="shadow")PyModuleInstances.StoreName(c,"unit",11L);
        });
        Register(r,true,c=>{calls.Add("r");PyModuleInstances.ImportQualifiedSite(c,r,leaf,0,"x~saved");});
        Register(leaf,false,c=>{
            calls.Add("leaf");PyModuleInstances.StoreName(c,"x",42L);
            if(mode=="later-swap"){
                var fake=PyModuleInstances.Create(a);fake.State=2;Cache[a]=fake;
            }
        });
        PyModuleInstances.BindQualifiedLineage(r,tape);Assert.Empty(calls);
        try{
            if(mode=="failed"){
                Assert.Throws<PyValueError>(()=>PyModules.Import(r));
                Assert.Equal(new[]{"a","b"},calls);Assert.False(PyModules.TryCached(b,out _));return;
            }
            if(mode is "active" or "active-caught"){
                Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));
                Assert.Equal(new[]{"a","b"},calls);Assert.False(PyModules.TryCached(b,out _));return;
            }
            var m=PyModules.Import(b);var top=PyModules.Import(a);
            if(mode=="fake"){var fake=PyModuleInstances.Create(b);fake.State=2;Cache[b]=fake;top.SetAttr("mid",fake);}
            if(mode=="detach")top.SetAttr("mid",11L);
            if(mode=="spec")m.SetAttr("__spec__",PyNone.Instance);
            if(mode=="path")m.SetAttr("__path__",new PyList());
            if(mode=="ok"){
                var result=PyModules.Import(r);Assert.Equal(42L,result.GetAttr("saved"));Assert.Same(result,m.GetAttr("unit"));Assert.Equal(new[]{"a","b","r","leaf"},calls);return;
            }
            if(mode=="path")Assert.ThrowsAny<PyException>(()=>PyModules.Import(r));else Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));
            Assert.False(PyModules.TryCached(r,out _));if(mode!="later-swap")Assert.Equal(new[]{"a","b"},calls);
            else Assert.Equal(new[]{"a","b","r","leaf"},calls);
        }finally{Cache.Remove(a);Cache.Remove(b);Cache.Remove(r);Cache.Remove(leaf);}
    }
    [Theory][InlineData("wrong-order")][InlineData("missing")][InlineData("duplicate")][InlineData("source-path")][InlineData("warm")]
    public void ColdBindingRejectsUnprovenAncestorsWithoutEffects(string mode)
    {
        string a=Unique(),b=a+".mid",r=b+".unit",l=r+".leaf";int effects=0;
        Register(a,true,_=>effects++);Register(b,true,_=>effects++,mode=="source-path"?"/else/mid/__init__.py":null);
        Register(r,true,_=>effects++);Register(l,false,_=>effects++);
        if(mode=="warm")PyModules.Import(a);int initial=effects;
        string chain=mode switch{"wrong-order"=>b+","+a,"missing"=>b,"duplicate"=>a+","+a,_=>a+","+b};
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedLineage(r,$"{chain}/p|{r}|{l}!x~y;m|{l}|"));
        Assert.Equal(initial,effects);Assert.False(PyModules.TryCached(r,out _));
    }
}
#endif

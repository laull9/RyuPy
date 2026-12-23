// 同一活跃包可以提供已签发属性和真实硬源；先完成所有子发现，再写到真实接收模块而不是父包。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedAncestorFromListTests
{
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    [Theory][InlineData("ok")][InlineData("stage1")][InlineData("stale")][InlineData("fake")][InlineData("old")][InlineData("cycle")]
    public void MixedParentSourceAndSeveralDirectChildren(string change)
    {
        string r="p"+Guid.NewGuid().ToString("N"),a=r+".a",b=r+".b",v=r+".receiver",src=r+".src";int started=0;PyModule? escaped=null;
        void Reg(string n,bool pkg,PyModuleExecute init){
            string p=n.Replace('.','/')+(pkg?"/__init__.py":".py");PyModules.RegisterInstanceSourceLocated(n,pkg?n:r,System.IO.Path.GetFileName(p),1,"/test/"+p,pkg,init);
        }
        string recipe=change=="cycle"?"@receiver~first+held~cached+b~second":"@a~first+held~cached+b~second";
        Reg(r,true,c=>{PyModuleInstances.ImportQualifiedSite(c,r,src,0,"k~held");PyModuleInstances.ImportQualifiedSite(c,r,v,1,"*");});
        Reg(src,false,c=>PyModuleInstances.StoreName(c,"k",PyNone.Instance));
        Reg(v,false,c=>{escaped=(PyModule)Cache[v]!;PyModuleInstances.ImportQualifiedSite(c,v,r,0,recipe);});
        Reg(a,false,c=>{started++;});
        Reg(b,false,c=>{
            started++;Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("first"));
            if(change=="stage1")throw new PyValueError("late discovery");
            if(change=="stale")((PyModule)Cache[src]!).SetAttr("k",14L);
            if(change=="fake")Cache[a]=Cache[b];
        });
        string tape=$"p|{r}|{src}!k~held,{v}!*;m|{src}|;m|{a}|;m|{b}|;m|{v}|{r}!{recipe}";
        if(change=="old"){Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedOrigins(r,tape));Assert.Equal(0,started);return;}
        if(change=="cycle"){Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedParentSearch(r,tape));Assert.Equal(0,started);return;}
        PyModuleInstances.BindQualifiedParentSearch(r,tape);
        if(change=="ok"){
            var result=PyModules.Import(r);Assert.Same(Cache[a],result.GetAttr("first"));Assert.Same(Cache[b],result.GetAttr("second"));Assert.Same(PyNone.Instance,result.GetAttr("cached"));
        }else{
            if(change=="stage1")Assert.Throws<PyValueError>(()=>PyModules.Import(r));else Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));
            Assert.False(PyModules.TryCached(v,out _));Assert.False(PyModules.TryCached(r,out _));
            if(change=="stale")Assert.Same(Cache[a],escaped!.GetAttr("first"));
            else Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("first"));
            Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("cached"));Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("second"));
        }
        Assert.Equal(2,started);
    }
}
#endif

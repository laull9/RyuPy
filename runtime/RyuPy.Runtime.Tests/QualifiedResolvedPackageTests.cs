// 真实代码、活缓存、实际父子先后，以及单次准备和失败前缀；不靠名称形状签发身份。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedResolvedPackageTests
{
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    private static void Reg(string name,bool package,PyModuleExecute run){
        string file=name.Replace('.','/')+(package?"/__init__.py":".py");
        PyModules.RegisterInstanceSourceLocated(name,package?name:name[..name.LastIndexOf('.')],System.IO.Path.GetFileName(file),1,"/test/"+file,package,run);
    }
    [Theory]
    [InlineData("ok")][InlineData("throw")][InlineData("donor")][InlineData("binding")][InlineData("owner")]
    public void LiveCompletedSourceMemberAndChildDiscoveryAtOneSite(string change){
        string r="r"+Guid.NewGuid().ToString("N"),p=r+".part",d=p+".values",item=p+".item",held=p+".held";
        string keys="item~first+held~last";int n=0,unseen=0;PyModule? escaped=null;
        Reg(r,true,c=>{escaped=(PyModule)Cache[r]!;PyModuleInstances.ImportQualifiedSite(c,r,p,0,keys);});
        Reg(p,true,c=>PyModuleInstances.ImportQualifiedSite(c,p,d,0,"v~held"));
        Reg(d,false,c=>PyModuleInstances.StoreName(c,"v",PyNone.Instance));
        Reg(held,false,c=>unseen++);
        Reg(item,false,c=>{
            n++;Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("first"));Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("last"));
            if(change=="throw")throw new PyValueError("stop in prepare");
            if(change=="donor")((PyModule)Cache[d]!).SetAttr("v",9L);
            if(change=="binding")((PyModule)Cache[p]!).SetAttr("held",9L);
            if(change=="owner")Cache[p]=Cache[d];
        });
        var tape=$"p|{r}|{p}!{keys};p|{p}|{d}!v~held;m|{d}|;m|{item}|;m|{held}|";
        PyModuleInstances.BindQualifiedPackageFromList(r,tape);
        try{
            if(change=="ok"){
                var done=PyModules.Import(r);Assert.Same(Cache[item],done.GetAttr("first"));Assert.Same(PyNone.Instance,done.GetAttr("last"));
            }else{
                if(change=="throw")Assert.Throws<PyValueError>(()=>PyModules.Import(r));else Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));
                if(change is "binding" or "donor")Assert.Same(Cache[item],escaped!.GetAttr("first"));else Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("first"));
                Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("last"));Assert.False(PyModules.TryCached(r,out _));
            }
            Assert.Equal(1,n);Assert.Equal(0,unseen);
        }finally{if(change=="owner")Cache.Remove(p);}
    }
    [Fact]
    public void NonStructuralSiblingBackedgeNeverGetsAnActivePackageRead(){
        string r="r"+Guid.NewGuid().ToString("N"),a=r+".one",b=r+".two";int started=0;
        Reg(r,true,_=>started++);Reg(a,true,_=>started++);Reg(b,true,_=>started++);
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedPackageFromList(r,$"p|{r}|{a}!v~v;p|{a}|{b}!v~v;p|{b}|{a}!v~v"));
        Assert.Equal(0,started);
    }
}
#endif

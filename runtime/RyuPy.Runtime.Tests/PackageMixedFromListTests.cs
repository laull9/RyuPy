// 不把当前包恰巧有键当作曾由原初始化事务发布；尤其验证失败前缀、来源代际与整表准备。
using System;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PackageMixedFromListTests
{
    private static string Root()=>"mixed"+Guid.NewGuid().ToString("N");
    private static void Reg(string p,string n,PyModuleExecute exec)
    {
        string f=n==p?"__init__.py":n[(p.Length+1)..]+".py";
        PyModules.RegisterInstanceSourceLocated(n,p,f,1,"/virtual/"+p+"/"+f,n==p,exec);
    }
    [Theory]
    [InlineData("forged")][InlineData("remapped")][InlineData("issuer-key")][InlineData("issuer-code")]
    public void AllParentKeysPreparedBeforeFirstCallerBinding(string change)
    {
        string p=Root(),src=p+".bank",recv=p+".reader";PyModule? archived=null;
        Reg(p,p,c=>{
            PyModuleInstances.ImportMixedSite(c,p,src,0,"v~first+w~second");
            if(!PyModules.TryCached(p,out var parent) || !PyModules.TryCached(src,out var donor))throw new Exception();
            if(change=="remapped")parent.SetAttr("second",99L);
            if(change=="issuer-key")donor.SetAttr("w",99L);
            if(change=="issuer-code")Reg(p,src,_=>throw new Exception("replacement not executable"));
            if(change=="forged")parent.SetAttr("hidden",88L);
            PyModuleInstances.ImportMixedSite(c,p,recv,1,"*");
        });
        Reg(p,src,c=>{PyModuleInstances.StoreName(c,"v",3L);PyModuleInstances.StoreName(c,"w",4L);});
        string op=change=="forged"?"@first~one+hidden~end":"@first~one+second~end";
        Reg(p,recv,c=>{Assert.True(PyModules.TryCached(recv,out archived));PyModuleInstances.ImportMixedSite(c,recv,p,0,op);});
        PyModuleInstances.BindPackageMixedDag(p,$"{p}|{src}!v~first+w~second,{recv}!*;{src}|;{recv}|{p}!{op}");
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));
        Assert.NotNull(archived);Assert.Throws<PyAttributeError>(()=>archived.GetAttr("one"));
        Assert.False(PyModules.TryCached(p,out _));Assert.True(PyModules.TryCached(src,out _));Assert.False(PyModules.TryCached(recv,out _));
    }
    [Theory][InlineData("wrong-alias")][InlineData("old-abi")][InlineData("wrong-target")]
    public void ClosedMixedSiteMustMatchItsActualSourceAndAllAliases(string change)
    {
        string p=Root(),s=p+".s",other=p+".late";int starts=0;
        Reg(p,p,c=>{
            if(change=="wrong-alias")PyModuleInstances.ImportMixedSite(c,p,s,0,"actual~wrong");
            if(change=="old-abi")PyModuleInstances.ImportPackageStarDag(c,p,s,0);
            if(change=="wrong-target")PyModuleInstances.ImportMixedSite(c,p,other,0,"actual~alias");
        });
        Reg(p,s,c=>{starts++;PyModuleInstances.StoreName(c,"actual",8L);});Reg(p,other,_=>starts++);
        PyModuleInstances.BindPackageMixedDag(p,$"{p}|{s}!actual~alias,{other}!*;{s}|;{other}|");
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));Assert.Equal(0,starts);
    }
    [Fact]
    public void MatchingPublicCodeAndFinishedBitCannotForgeCompletedSource()
    {
        string p=Root(),a=p+".a",b=p+".b";int executed=0;
        Reg(p,p,c=>PyModuleInstances.ImportMixedSite(c,p,a,0,"value~alias"));
        Reg(p,a,c=>{executed++;PyModuleInstances.StoreName(c,"value",7L);});
        Reg(p,b,_=>{});
        PyModuleInstances.BindPackageMixedDag(p,$"{p}|{a}!value~alias,{b}!*;{a}|;{b}|");
        // 与宿主换代负控一致：模拟同代码/同名/同元数据、但没有真实执行收据的缓存对象。
        var cache=(System.Collections.IDictionary)typeof(PyModules).GetField("Cache",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Static)!.GetValue(null)!;
        var falseWarm=PyModuleInstances.Create(a);falseWarm.State=2;falseWarm.SetAttr("value",99L);
        cache[a]=falseWarm;
        try{Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));Assert.Equal(0,executed);}
        finally{cache.Remove(a);}
    }
    [Fact]
    public void OrdinaryNamedReadKeepsPrefixAndPreciseImportErrorBeforeAnotherWrite()
    {
        string p=Root(),q=p+".q",r=p+".r";PyModule? old=null;
        Reg(p,p,c=>{Assert.True(PyModules.TryCached(p,out old));PyModuleInstances.ImportMixedSite(c,p,q,0,"ready~first+missing~second+last~end");});
        Reg(p,q,c=>{PyModuleInstances.StoreName(c,"ready",11L);PyModuleInstances.StoreName(c,"last",19L);});
        Reg(p,r,_=>throw new Exception("not reached"));
        PyModuleInstances.BindPackageMixedDag(p,$"{p}|{q}!ready~first+missing~second+last~end,{r}!*;{q}|;{r}|");
        var err=Assert.Throws<PyImportError>(()=>PyModules.Import(p));
        Assert.Equal(q,err.UserAttributes["name"]);Assert.Equal("/virtual/"+p+"/q.py",err.UserAttributes["path"]);
        Assert.Equal(11L,old!.GetAttr("first"));Assert.Throws<PyAttributeError>(()=>old.GetAttr("second"));Assert.Throws<PyAttributeError>(()=>old.GetAttr("end"));
        Assert.True(PyModules.TryCached(q,out _));Assert.False(PyModules.TryCached(r,out _));
    }
}

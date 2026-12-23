// 真正的原生注册、两层父事务、失败部分写、已完成缓存、非计划导入及伪造热缓存，均不靠字符串假设。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedOriginTests
{
    private static string Root()=>"q"+Guid.NewGuid().ToString("N");
    private static void Register(string name,bool package,PyModuleExecute init)
    {
        string owner=package?name:name[..name.LastIndexOf('.')];
        string file=name.Replace('.','/')+(package?"/__init__.py":".py");
        PyModules.RegisterInstanceSourceLocated(name,owner,System.IO.Path.GetFileName(file),1,"/qualified/"+file,package,init);
    }
    [Theory][InlineData("ok")][InlineData("parent")][InlineData("issuer")][InlineData("stale")][InlineData("old-binder")]
    public void ActiveParentRequiresExactNativePublishedGeneration(string change)
    {
        string root=Root(),leaf=root+".leaf",lib=Root();
        var obj=new object();var names=new Dictionary<string,object?>{{"key",obj}};int starts=0;
        PyModules.RegisterBootstrapDictionary(lib,names,initialize:()=>starts++);
        Register(root,true,c=>{
            PyModuleInstances.ImportQualifiedSite(c,root,lib,0,"key~prior");
            if(change=="parent" && PyModules.TryCached(root,out var p))p.SetAttr("prior",9L);
            if(change=="issuer")names["key"]=new object();
            if(change=="stale")((System.Collections.IDictionary)typeof(PyModules).GetField("Cache",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Static)!.GetValue(null)!).Remove(lib);
            PyModuleInstances.ImportQualifiedSite(c,root,leaf,1,"keep~copy");
        });
        Register(leaf,false,c=>PyModuleInstances.ImportQualifiedSite(c,leaf,root,0,"@prior~keep"));
        string tape=$"p|{root}|#{lib}!key~prior,{leaf}!keep~copy;m|{leaf}|{root}!@prior~keep";
        if(change=="old-binder"){
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedOrigins(root,tape));
            Assert.Equal(0,starts);return;
        }
        PyModuleInstances.BindQualifiedNativeNames(root,tape);Assert.Equal(0,starts);
        if(change=="ok")Assert.Same(obj,PyModules.Import(root).GetAttr("copy"));
        else{
            Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(root));Assert.False(PyModules.TryCached(root,out _));Assert.False(PyModules.TryCached(leaf,out _));
        }
        Assert.Equal(1,starts);
    }
    [Theory]
    [InlineData("ok")][InlineData("renamed")][InlineData("forged")][InlineData("unplanned")][InlineData("cache")][InlineData("omitted")]
    public void DeepInitializersUseAuthenticatedParentAndLiveDonor(string change)
    {
        string root=Root(),hub=root+".box",leaf=hub+".leaf",bank=root+".bank",unplanned=root+".unused";
        var starts=new List<string>();int hidden=0; PyModule? subject=null;
        void Site(object c,string owner,string target,long n,string recipe)=>PyModuleInstances.ImportQualifiedSite(c,owner,target,n,recipe);
        Register(root,true,c=>{starts.Add("root");Site(c,root,leaf,0,"kept~original");Site(c,root,hub,1,"*");});
        Register(bank,false,c=>{starts.Add("bank");PyModuleInstances.StoreName(c,"amount",PyNone.Instance);});
        Register(hub,true,c=>{
            starts.Add("hub");Site(c,hub,bank,0,"amount~prior");
            if(change=="renamed"){Assert.True(PyModules.TryCached(hub,out var m));m.SetAttr("prior",1L);}
            if(change=="forged"){Assert.True(PyModules.TryCached(bank,out var m));m.SetAttr("amount",9L);}
            if(change=="unplanned"){try{PyModules.Import(unplanned);}catch(PyNotImplementedError){}}
            if(change=="omitted")return;
            Site(c,hub,leaf,1,"*");
        });
        Register(leaf,false,c=>{
            starts.Add("leaf");Assert.True(PyModules.TryCached(leaf,out subject));
            Site(c,leaf,hub,0,"@prior~kept");
        });
        Register(unplanned,false,c=>hidden++);
        string tape=$"p|{root}|{leaf}!kept~original,{hub}!*;p|{hub}|{bank}!amount~prior,{leaf}!*;m|{leaf}|{hub}!@prior~kept;m|{bank}|";
        PyModuleInstances.BindQualifiedOrigins(root,tape);
        var cache=(System.Collections.IDictionary)typeof(PyModules).GetField("Cache",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Static)!.GetValue(null)!;
        if(change=="cache"){var fake=PyModuleInstances.Create(leaf);fake.State=2;cache[leaf]=fake;}
        try{
            if(change=="ok"){
                var m=PyModules.Import(root);
                Assert.Same(PyNone.Instance,m.GetAttr("original"));Assert.Same(PyNone.Instance,m.GetAttr("kept"));
                Assert.Equal(new[]{"root","hub","bank","leaf"},starts);
                Assert.Same(subject,((PyModule)m.GetAttr("box")!).GetAttr("leaf"));
                Assert.Same(m,PyModules.Import(root));
            }else{
                Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(root));Assert.False(PyModules.TryCached(root,out _));Assert.False(PyModules.TryCached(hub,out _));
                if(change=="cache")Assert.DoesNotContain("leaf",starts);
                if(subject is not null)Assert.Throws<PyAttributeError>(()=>subject.GetAttr("kept"));
            }
            Assert.Equal(0,hidden);
        }finally{if(change=="cache")cache.Remove(leaf);}
    }
    [Fact]
    public void OrderedStarFailureRetainsBoundPrefixAndWarmDependencyAcrossNewParent()
    {
        string root=Root(), bridge=root+".layer", receiver=bridge+".exporter", leaf=root+".values";
        var visited=new List<PyModule>();int starts=0, tries=0;
        Register(root,true,c=>PyModuleInstances.ImportQualifiedSite(c,root,receiver,0,"*"));
        Register(bridge,true,c=>{});
        Register(receiver,false,c=>{
            Assert.True(PyModules.TryCached(receiver,out var id));visited.Add(id);
            PyModuleInstances.ImportQualifiedSite(c,receiver,leaf,0,"*");
        });
        Register(leaf,false,c=>{
            starts++;
            PyModuleInstances.StoreName(c,"keep",7L);
            PyModuleInstances.StoreName(c,"__all__",new PyList(new object?[]{"keep","missing"}));
        });
        PyModuleInstances.BindQualifiedOrigins(root,$"p|{root}|{receiver}!*;p|{bridge}|;m|{receiver}|{leaf}!*;m|{leaf}|");
        Assert.Throws<PyAttributeError>(()=>PyModules.Import(root));tries++;
        Assert.Equal(7L,visited[0].GetAttr("keep"));Assert.False(PyModules.TryCached(root,out _));
        Assert.True(PyModules.TryCached(leaf,out var successful));Assert.True(PyModules.TryCached(bridge,out var savedBridge));
        successful.SetAttr("missing",9L); var retried=PyModules.Import(root);tries++;
        Assert.Equal(2,tries);Assert.Equal(1,starts);Assert.Equal(2,visited.Count);Assert.NotSame(visited[0],visited[1]);
        Assert.Equal(9L,retried.GetAttr("missing"));Assert.Equal(7L,retried.GetAttr("keep"));
        // CPython 不会把失败父包曾有的暖子项再挂到新父对象；子对象仍在真正的模块缓存。
        Assert.Throws<PyAttributeError>(()=>retried.GetAttr("layer"));Assert.Same(visited[1],savedBridge.GetAttr("exporter"));
    }
    [Theory]
    [InlineData("cycle")][InlineData("not-parent")][InlineData("late")][InlineData("detached")][InlineData("wrong-location")]
    public void InvalidPlanIsAtomicAndNeverExecutesParticipant(string kind)
    {
        string root=Root(),a=root+".a",b=root+".b";int executed=0;
        Register(root,true,_=>executed++);Register(a,false,_=>executed++);
        if(kind=="wrong-location")PyModules.RegisterInstanceSourceLocated(b,root,"b.py",1,"/outside/b.py",false,_=>executed++);
        else Register(b,false,_=>executed++);
        string last=kind switch {"cycle"=>a+"!*","not-parent"=>a+"!@key~v","late"=>root+"!@key~v",_=>""};
        string middle=kind is "cycle" or "not-parent"?b+"!*":"";
        string first=kind=="detached"?a+"!*":b+"!*,"+a+"!key~key";
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedOrigins(root,$"p|{root}|{first};m|{a}|{middle};m|{b}|{last}"));
        Assert.Equal(0,executed);
        if(kind!="wrong-location"){
            PyModuleInstances.BindQualifiedOrigins(root,$"p|{root}|{a}!*;m|{a}|");
            Assert.Equal(0,executed);
        }
    }
}
#endif

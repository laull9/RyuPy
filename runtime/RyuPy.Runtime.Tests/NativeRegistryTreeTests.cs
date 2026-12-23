// 随机命名的真实原生四至七层登记；路径、缓存和父属性各自都是必要条件。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class NativeRegistryTreeTests
{
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    private static string NewRoot()=>"q"+Guid.NewGuid().ToString("N");
    [Theory][InlineData(2,"ok")][InlineData(3,"retry")][InlineData(5,"ok")][InlineData(4,"mutate-in-init")]
    [InlineData(3,"root-path")][InlineData(3,"middle-path")][InlineData(3,"replacement")][InlineData(3,"attribute")][InlineData(3,"spec")]
    [InlineData(3,"lost-warm")][InlineData(3,"cold-shadow")][InlineData(3,"old-abi")][InlineData(3,"plain")]
    public void AuthenticatesEveryEdgeAndRetainsOriginalLeafHooks(int depth,string arm){
        var root=NewRoot();var path=new List<string>{root};PyModules.RegisterExactCatalogPackage(root,new());
        for(int n=0;n<depth;n++){string parent=path[^1],key="p"+n;PyModules.RegisterCatalogSubpackage(parent,key,new());path.Add(parent+"."+key);}
        string owner=path[^1],end=owner+".record";int calls=0,sets=0;var original=new object();
        if(arm=="plain")PyModules.RegisterBootstrapDictionary(end,new(){{"value",original}});else
        PyModules.RegisterExactCatalogChild(owner,"record",new(){{"value",original}},()=>{
            calls++;foreach(string n in path){Assert.True(PyModules.TryCached(n,out var parent));Assert.Equal(2,parent!.State);}
            for(int i=1;i<path.Count;i++)Assert.Same(Cache[path[i]],((PyModule)Cache[path[i-1]]!).GetAttr("p"+(i-1)));
            Assert.True(PyModules.TryCached(end,out var active));Assert.Equal(1,active!.State);
            if(arm=="retry" && calls==1)throw new PyValueError("first");
            if(arm=="mutate-in-init")((PyModule)Cache[root]!).SetAttr("p0",PyNone.Instance);
        },(s,_)=>{if(s=="value")sets++;});
        if(arm=="old-abi"){Assert.Throws<PyNotImplementedError>(()=>PyModules.BindCatalogNames(end,["value"]));Assert.Equal(0,calls);return;}
        if(arm=="plain"){Assert.Throws<PyNotImplementedError>(()=>PyModules.BindRegistryTreeNames(end,["value"]));Assert.Equal(0,calls);return;}
        var g=PyModules.BindRegistryTreeNames(end,["value"]);Assert.Equal(0,calls);
        if(arm=="cold-shadow"){PyModules.Import(owner).SetAttr("record",PyNone.Instance);Assert.Throws<PyNotImplementedError>(()=>g.Import());Assert.Equal(0,calls);return;}
        if(arm=="mutate-in-init"){Assert.Throws<PyNotImplementedError>(()=>g.Import());Assert.Equal(1,calls);Assert.True(PyModules.TryCached(end,out _));Assert.Throws<PyNotImplementedError>(()=>g.Import());return;}
        if(arm=="retry"){
            Assert.Throws<PyValueError>(()=>g.Import());Assert.False(PyModules.TryCached(end,out _));Assert.Throws<PyAttributeError>(()=>((PyModule)Cache[owner]!).GetAttr("record"));
        }
        var m=g.Import();Assert.Same(original,g.Read(m,"value"));Assert.Same(m,PyModules.Import(end));
        Assert.Equal(arm=="retry"?2:1,calls);m.SetAttr("value",PyNone.Instance);Assert.Equal(1,sets);Assert.Same(PyNone.Instance,g.Read(m,"value"));
        foreach(var n in path){var p=(PyModule)Cache[n]!;Assert.Equal(n,p.GetAttr("__package__"));var pySpec=p.GetAttr("__spec__")!;
            Assert.Same(p.GetAttr("__path__"),PyModuleSpec.Get(Assert.IsType<PyInstance>(pySpec),"submodule_search_locations"));}
        var middle=(PyModule)Cache[path[1]]!;
        switch(arm){
          case "root-path":((PyList)((PyModule)Cache[root]!).GetAttr("__path__")!).Append("other");break;
          case "middle-path":((PyList)middle.GetAttr("__path__")!).Append("other");break;
          case "spec":middle.SetAttr("__spec__",PyNone.Instance);break;
          case "replacement":Cache[path[1]]=Cache[root];break;
          case "attribute":((PyModule)Cache[root]!).SetAttr("p0",PyNone.Instance);break;
          case "lost-warm":Cache.Remove(path[1]);break;
          default:return;
        }
        Assert.Throws<PyNotImplementedError>(()=>g.Read(m,"value"));Assert.Throws<PyNotImplementedError>(()=>g.Import());Assert.Equal(1,calls);
    }
    [Fact]public void FlatDictionaryOrPublishedAliasCannotBecomePackageParent(){
        string owner=NewRoot(),canonical=NewRoot();PyModules.RegisterBootstrapDictionary(owner,new());PyModules.RegisterBootstrapDictionary(canonical,new(){{"x",1L}});
        PyModules.PublishExactCatalogAlias(owner,"path",canonical);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.RegisterCatalogSubpackage(owner+".path","bad",new()));
        Assert.Throws<PyNotImplementedError>(()=>PyModules.BindRegistryTreeNames(owner+".path.bad",["x"]));
        Assert.Equal(1L,PyModules.BindRegistryTreeNames(owner+".path",["x"]).Read((PyModule)Cache[canonical]!,"x"));
    }
}
#endif

// 不使用库名匹配；普通包目录与非包别名均以真实登记、缓存、挂接和原始键集测试。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class NativeRegistryCatalogTests
{
    private static string N()=>"reg"+Guid.NewGuid().ToString("N");
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    [Theory][InlineData("ok")][InlineData("warm")][InlineData("path")][InlineData("spec")][InlineData("fake")][InlineData("shadow")][InlineData("write")]
    public void DirectoryAndActualInitializerBackTheMember(string mode)
    {
        string p=N(),k="part",q=p+"."+k;var data=new Dictionary<string,object?>{{"x",null},{"other",4L}};int calls=0;
        PyModules.RegisterExactCatalogPackage(p,new());PyModules.RegisterExactCatalogChild(p,k,data,()=>calls++);
        var grant=PyModules.BindCatalogNames(q,["x"]);Assert.False(PyModules.TryCached(p,out _));Assert.Equal(0,calls);
        var parent=PyModules.Import(p);var path=Assert.IsType<PyList>(parent.GetAttr("__path__"));
        var spec=Assert.IsType<PyInstance>(parent.GetAttr("__spec__"));Assert.Same(path,PyModuleSpec.Get(spec,"submodule_search_locations"));
        Assert.Equal(p,parent.GetAttr("__package__"));Assert.Equal("ryupy-native://registry/"+p,path.GetItem(0L));
        if(mode=="path")path.Append("/unplanned");
        if(mode=="spec")PyModuleSpec.Put(spec,"submodule_search_locations",new PyList());
        if(mode=="shadow")parent.SetAttr(k,1L);
        if(mode=="fake")Cache[q]=parent;
        if(mode=="warm")PyModules.Import(q);
        if(mode is "path" or "spec" or "shadow" or "fake"){Assert.Throws<PyNotImplementedError>(()=>grant.Import());Assert.Equal(0,calls);return;}
        var leaf=grant.Import();Assert.Same(leaf,PyModules.Import(q));Assert.Same(leaf,parent.GetAttr(k));Assert.Equal(1,calls);
        Assert.Null(grant.Read(leaf,"x"));leaf.SetAttr("x",PyNone.Instance);Assert.Same(PyNone.Instance,grant.Read(leaf,"x"));
        Assert.Throws<PyNotImplementedError>(()=>grant.Read(leaf,"other"));
        if(mode=="write"){parent.SetAttr(k,2L);Assert.Throws<PyNotImplementedError>(()=>grant.Read(leaf,"x"));}
    }
    [Theory][InlineData("ok")][InlineData("owner")][InlineData("alias")][InlineData("origin")][InlineData("registration")]
    public void NonpackageAliasIsAlreadyPublishedCanonicalObject(string mode)
    {
        string p=N(),canonical=N(),alias=p+".part";var v=new object();
        PyModules.RegisterBootstrapDictionary(p,new());PyModules.RegisterBootstrapDictionary(canonical,new(){{"x",v}});
        PyModules.PublishExactCatalogAlias(p,"part",canonical);var grant=PyModules.BindCatalogNames(alias,["x"]);
        var target=grant.Import();Assert.Same(target,PyModules.Import(canonical));Assert.Same(target,PyModules.Import(alias));
        var owner=PyModules.Import(p);Assert.Same(target,owner.GetAttr("part"));Assert.Equal(canonical,target.GetAttr("__name__"));
        Assert.Throws<PyAttributeError>(()=>owner.GetAttr("__path__"));Assert.Equal("",target.GetAttr("__package__"));
        if(mode=="owner")owner.SetAttr("part",PyNone.Instance);
        if(mode=="alias")Cache[alias]=owner;
        if(mode=="origin")Cache[canonical]=owner;
        if(mode=="registration")PyModules.RegisterNative(canonical,new(){{"x",v}});
        if(mode=="ok"){
            Assert.Same(v,grant.Read(target,"x"));target.SetAttr("x",null);Assert.Null(grant.Read(target,"x"));
        }else Assert.Throws<PyNotImplementedError>(()=>grant.Read(target,"x"));
    }
    [Fact]public void ColdMemberCannotSkipIndexAndCannotPretendToHaveAFile()
    {
        string p=N();var q=p+".item";int calls=0;
        PyModules.RegisterExactCatalogPackage(p,new());PyModules.RegisterExactCatalogChild(p,"item",new(){{"v",1L}},()=>calls++);
        PyModules.RegisterBootstrapDictionary(p+".foreign",new(){{"v",9L}},initialize:()=>calls++);
        var parent=PyModules.Import(p);
        Assert.Throws<PyAttributeError>(()=>parent.GetAttr("__file__"));
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p+".foreign"));
        Assert.Throws<PyNotImplementedError>(()=>PyModules.NativeDictionaryNames.BindCore(q,["v"],true).Import());
        Assert.False(PyModules.TryCached(q,out _));Assert.Equal(0,calls);
        ((PyList)parent.GetAttr("__path__")!).Append("/changed");
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(q));Assert.Equal(0,calls);
    }
    [Fact]public void RegistrationTextCannotForgeEitherRole()
    {
        string n=N();PyModules.RegisterBootstrapDictionary(n,new());PyModules.RegisterBootstrapDictionary(n+".part",new(){{"x",1L}});
        Assert.Throws<PyNotImplementedError>(()=>PyModules.BindCatalogNames(n+".part",["x"]));
        Assert.Throws<PyNotImplementedError>(()=>PyModules.RegisterExactCatalogChild(n,"other",new()));
    }
}
#endif

// 不凭名字判断库。独立名字和顺序、假热缓存、替换注册、原字典的重绑定和冷失败重试。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class OriginalDictionaryNamesTests
{
    private static string Unique()=>"q"+Guid.NewGuid().ToString("N");
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    [Theory][InlineData(false)][InlineData(true)]
    public void RequiresTheRealModuleAndReadsOnlyOriginallyDeclaredRequestedKeys(bool warm)
    {
        string name=Unique();
        var store=new Dictionary<string,object?>(StringComparer.Ordinal){{"one",new object()},{"two",PyNone.Instance},{"notRequested",9L}};
        int init=0;PyModules.RegisterBootstrapDictionary(name,store,initialize:()=>init++);
        var m=warm?PyModules.Import(name):null;
        var p=PyModules.NativeDictionaryNames.Bind(name,"two","one","two");
        Assert.Equal(warm?1:0,init);var loaded=p.Import();
        Assert.Same(m??loaded,loaded);Assert.Same(loaded,PyModules.Import(name));Assert.Equal(1,init);
        Assert.Same(PyNone.Instance,p.Read(loaded,"two"));var old=p.Read(loaded,"one");loaded.SetAttr("one",PyNone.Instance);
        Assert.Same(PyNone.Instance,p.Read(loaded,"one"));Assert.NotSame(old,p.Read(loaded,"one"));
        Assert.Throws<PyNotImplementedError>(()=>p.Read(loaded,"notRequested"));loaded.SetAttr("late",42L);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.NativeDictionaryNames.Bind(name,"late"));
        var writes=new List<object?>();store.Remove("two");
        Assert.Throws<PyNotImplementedError>(()=>{writes.Add(p.Read(loaded,"one"));writes.Add(p.Read(loaded,"two"));});
        Assert.Same(PyNone.Instance,Assert.Single(writes));Assert.Equal(1,init);
    }
    [Theory][InlineData("host")][InlineData("callback")][InlineData("missing")][InlineData("child")]
    [InlineData("getattr")][InlineData("path")][InlineData("candidate")]
    public void RefusesUnprovenOriginWithoutCallbacks(string kind)
    {
        string name=Unique();int effects=0;var values=new Dictionary<string,object?>{{"x",1L}};
        if(kind=="host")PyModules.RegisterNative(name,values);
        else if(kind=="callback")PyModules.RegisterNativeLazy(name,"","",()=>effects++,_=>{effects++;return 3L;},(_,_,_)=>effects++);
        else if(kind!="missing")PyModules.RegisterBootstrapDictionary(name,values,initialize:()=>effects++);
        if(kind=="getattr")values["__getattr__"]=new object();
        if(kind=="path")values["__path__"]=new object();
        if(kind=="child")PyModules.RegisterNative(name+".sub",new());
        if(kind=="candidate")PyModules.RegisterCandidateInstance(name,"",name+".py",1,"/test/"+name+".py",false,_=>effects++);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.NativeDictionaryNames.Bind(name,"x"));
        Assert.Equal(0,effects);Assert.False(PyModules.TryCached(name,out _));
    }
    [Theory][InlineData("cache")][InlineData("registration")][InlineData("getter")][InlineData("warm")]
    public void ExistingPlanDoesNotAuthorizeAnUnrelatedCacheOrChangedRegistration(string kind)
    {
        string name=Unique(),other=Unique();var values=new Dictionary<string,object?>{{"x",7L}};int calls=0;
        PyModules.RegisterBootstrapDictionary(name,values,initialize:()=>calls++);
        PyModules.RegisterBootstrapDictionary(other,new(){{"x",13L}});
        var p=PyModules.NativeDictionaryNames.Bind(name,"x");var good=p.Import();var wrong=PyModules.Import(other);
        if(kind=="cache")Cache[name]=wrong;
        if(kind=="registration")PyModules.RegisterBootstrapDictionary(name,new(){{"x",33L}});
        if(kind=="getter")values.Add("__getattr__",new object());
        if(kind=="warm"){Cache[name]=new PyModule(name,"","",()=>{},_=>1L,(_,_,_)=>{},isNativeRegistration:true){State=2};}
        try{
            Assert.Throws<PyNotImplementedError>(()=>p.Read(good,"x"));
            Assert.Throws<PyNotImplementedError>(()=>p.Import());
            Assert.Throws<PyNotImplementedError>(()=>PyModules.NativeDictionaryNames.Bind(name,"x"));
            Assert.Equal(1,calls);
        }finally{Cache.Remove(name);}
    }
    [Fact]public void InitializationFailureIsNotAnIssuedReceiptAndRetryOwnsNewCache()
    {
        string name=Unique();int starts=0;var values=new Dictionary<string,object?>{{"x",91L}};
        PyModules.RegisterBootstrapDictionary(name,values,initialize:()=>{if(++starts==1)throw new PyValueError("first");});
        var p=PyModules.NativeDictionaryNames.Bind(name,"x");Assert.Equal(0,starts);
        Assert.Throws<PyValueError>(()=>p.Import());Assert.False(PyModules.TryCached(name,out _));
        var m=PyModules.Import(name);Assert.Same(m,p.Import());Assert.Equal(91L,p.Read(m,"x"));Assert.Equal(2,starts);
    }
}
#endif

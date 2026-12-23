// 真实活跃包同时是 fromlist 的接收者和来源；两个阶段的失败有不同的可见前缀，依赖缓存仍按代际复用。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedSelfFromListTests
{
    private static string Name()=>"self"+Guid.NewGuid().ToString("N");
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    private static void Register(string r,string n,bool pkg,PyModuleExecute f){
        string path=n.Replace('.','/')+(pkg?"/__init__.py":".py");PyModules.RegisterInstanceSourceLocated(n,pkg?n:r,System.IO.Path.GetFileName(path),1,"/test/"+path,pkg,f);
    }
    [Theory][InlineData("retry")][InlineData("shadow")][InlineData("cache")][InlineData("parent-path")][InlineData("code")]
    public void LoadEveryTargetBeforeFirstAliasButReadAndWriteEachSeparately(string kind)
    {
        string r=Name(),first=r+".a",second=r+".b";var roots=new List<PyModule>();int a=0,b=0;
        const string keys="@a~aa+b~bb+a~again";
        Register(r,r,true,c=>{
            Assert.True(PyModules.TryCached(r,out var obj));roots.Add(obj);
            if(kind=="shadow")obj.SetAttr("b",0L);
            if(kind=="cache")Cache[second]=obj;
            if(kind=="parent-path")((PyList)obj.GetAttr("__path__")!).Append("/alias");
            if(kind=="code")PyModules.RegisterNative(second,new());
            PyModuleInstances.ImportQualifiedSite(c,r,r,0,keys);
        });
        Register(r,first,false,_=>a++);
        Register(r,second,false,_=>{
            b++;var obj=roots[^1];Assert.Throws<PyAttributeError>(()=>obj.GetAttr("aa"));
            if(b==1)throw new PyValueError("second initialization failed");
        });
        PyModuleInstances.BindQualifiedOrigins(r,$"p|{r}|{r}!{keys};m|{first}|;m|{second}|");
        try{
            if(kind=="retry"){
                Assert.Throws<PyValueError>(()=>PyModules.Import(r));
                Assert.False(PyModules.TryCached(r,out _));Assert.False(PyModules.TryCached(second,out _));Assert.True(PyModules.TryCached(first,out var old));
                Assert.Same(old,roots[0].GetAttr("a"));Assert.Throws<PyAttributeError>(()=>roots[0].GetAttr("aa"));
                var done=PyModules.Import(r);Assert.NotSame(roots[0],done);Assert.Same(old,done.GetAttr("aa"));Assert.Same(old,done.GetAttr("again"));
                Assert.Throws<PyAttributeError>(()=>done.GetAttr("a"));Assert.Same(done.GetAttr("bb"),done.GetAttr("b"));Assert.Equal(1,a);Assert.Equal(2,b);
            }else{
                Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));Assert.Equal(0,b);
                if(kind is "shadow" or "cache"){Assert.Equal(1,a);Assert.Same(roots[0].GetAttr("a"),roots[0].GetAttr("aa"));}
                else Assert.Throws<PyAttributeError>(()=>roots[0].GetAttr("aa"));
                Assert.Throws<PyAttributeError>(()=>roots[0].GetAttr("bb"));
            }
        }finally{if(kind=="cache")Cache.Remove(second);}
    }
}
#endif

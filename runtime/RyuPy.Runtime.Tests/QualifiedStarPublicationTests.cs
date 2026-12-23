// 活跃祖先从星号获得的证明属于最后一次实际成功写的模块，未被覆盖的键仍须核验原来源。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedStarPublicationTests
{
    [Theory]
    [InlineData("unchanged")][InlineData("former")][InlineData("actual")][InlineData("new")]
    [InlineData("kept")][InlineData("parent")][InlineData("cache")][InlineData("invented")]
    public void ExactOriginOfEachCommittedKeyIncludingIdenticalValue(string change)
    {
        string r="key"+Guid.NewGuid().ToString("N"),a=r+".a",b=r+".b",v=r+".v";var same=new object();
        var cache=(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
        void Register(string n,bool pkg,PyModuleExecute execute){
            string suffix=n.Replace('.','/')+(pkg?"/__init__.py":".py");
            PyModules.RegisterInstanceSourceLocated(n,pkg?n:r,System.IO.Path.GetFileName(suffix),1,"/stars/"+suffix,pkg,execute);
        }
        static void Site(object c,string n,string t,int ord,string k)=>PyModuleInstances.ImportQualifiedSite(c,n,t,ord,k);
        Register(a,false,c=>{PyModuleInstances.StoreName(c,"keep",PyNone.Instance);PyModuleInstances.StoreName(c,"item",same);});
        Register(b,false,c=>{PyModuleInstances.StoreName(c,"item",same);PyModuleInstances.StoreName(c,"fresh",8L);
            PyModuleInstances.StoreName(c,"__all__",new PyList(new object?[]{"fresh","item","item"}));});
        string names=change=="invented"?"@keep~seen+fresh~extra+ghost~bad":"@keep~seen+fresh~extra+item~copy";
        Register(v,false,c=>Site(c,v,r,0,names));
        Register(r,true,c=>{
            Site(c,r,a,0,"keep~keep+item~item");Site(c,r,b,1,"*");
            var former=(PyModule)cache[a]!;var actual=(PyModule)cache[b]!;var parent=(PyModule)cache[r]!;
            switch(change){
                case "former":former.SetAttr("item",new object());break;
                case "actual":actual.SetAttr("item",new object());break;
                case "new":actual.SetAttr("fresh",19L);break;
                case "kept":former.SetAttr("keep",5L);break;
                case "parent":parent.SetAttr("fresh",9L);break;
                case "cache":cache[b]=former;break;
                case "invented":parent.SetAttr("ghost",PyNone.Instance);break;
            }
            Site(c,r,v,2,"*");
        });
        var tape=$"p|{r}|{a}!keep~keep+item~item,{b}!*,{v}!*;m|{a}|;m|{b}|;m|{v}|{r}!{names}";
        PyModuleInstances.BindQualifiedOrigins(r,tape);
        try{
            if(change is "former" or "unchanged"){
                var result=PyModules.Import(r);Assert.Same(same,result.GetAttr("copy"));
                Assert.Same(PyNone.Instance,result.GetAttr("seen"));Assert.Equal(8L,result.GetAttr("extra"));
            }else{
                Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));
                Assert.False(PyModules.TryCached(r,out _));Assert.False(PyModules.TryCached(v,out _));
            }
        }finally{if(change=="cache")cache.Remove(b);}
    }
}
#endif

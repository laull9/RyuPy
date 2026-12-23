// 普通 import 从真实规范来源载入；公开父值可为 None，但不可把未知回调/普通循环签成来源。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedModuleObjectTests
{
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    private static void Reg(string name,bool package,PyModuleExecute run){
        string file=name.Replace('.','/')+(package?"/__init__.py":".py");
        PyModules.RegisterInstanceSourceLocated(name,package?name:name[..name.LastIndexOf('.')],System.IO.Path.GetFileName(file),1,"/test/"+file,package,run);
    }
    [Theory]
    [InlineData("ok")][InlineData("donor")][InlineData("untracked")][InlineData("cache")][InlineData("abi")][InlineData("old")]
    public void RealRootAndLeafRemainDistinctFromPublicParentValue(string change){
        string r="q"+Guid.NewGuid().ToString("N"),leaf=r+".leaf",donor=r+".bank",read=r+".view";int began=0;PyModule? receiver=null;
        string asRoot="^"+r+"~"+r;
        var tape=$"p|{r}|{leaf}!%leaf~original,{donor}!v~leaf,{read}!*,{leaf}!{asRoot};m|{leaf}|;m|{donor}|;m|{read}|{leaf}!%leaf~seen";
        Reg(r,true,c=>{
            began++;PyModuleInstances.ImportQualifiedModuleObject(c,r,leaf,0,"%leaf~original");
            PyModuleInstances.ImportQualifiedSite(c,r,donor,1,"v~leaf");
            if(change=="untracked")PyModuleInstances.StoreName(c,"leaf",PyNone.Instance);
            if(change=="donor")((PyModule)Cache[donor]!).SetAttr("v",7L);
            if(change=="cache")Cache[leaf]=Cache[donor];
            PyModuleInstances.ImportQualifiedSite(c,r,read,2,"*");
            PyModuleInstances.ImportQualifiedModuleObject(c,r,leaf,3,asRoot);
        });Reg(leaf,false,_=>{});Reg(donor,false,c=>PyModuleInstances.StoreName(c,"v",PyNone.Instance));
        Reg(read,false,c=>{
            receiver=(PyModule)Cache[read]!;
            if(change=="abi")PyModuleInstances.ImportQualifiedSite(c,read,leaf,0,"%leaf~seen");
            else PyModuleInstances.ImportQualifiedModuleObject(c,read,leaf,0,"%leaf~seen");
        });
        if(change=="old"){Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedPackageFromList(r,tape));Assert.Equal(0,began);return;}
        PyModuleInstances.BindQualifiedModuleObjects(r,tape);
        try{
            if(change=="ok"){
                var root=PyModules.Import(r);Assert.Same(root,root.GetAttr(r));Assert.Same(PyNone.Instance,root.GetAttr("seen"));
                Assert.Same(Cache[leaf],root.GetAttr("original"));Assert.NotSame(root.GetAttr("original"),root.GetAttr("seen"));
            }else{
                Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));Assert.False(PyModules.TryCached(r,out _));
                Assert.Throws<PyAttributeError>(()=>receiver!.GetAttr("seen"));
            }
        }finally{if(change=="cache")Cache.Remove(leaf);}
    }
    [Fact]
    public void CanonicalLeafMayNotSmuggleReadOfActiveSiblingPackage(){
        string r="q"+Guid.NewGuid().ToString("N"),a=r+".a",b=r+".b",x=a+".x";int count=0;
        Reg(r,true,_=>count++);Reg(a,true,_=>count++);Reg(b,false,_=>count++);Reg(x,false,_=>count++);
        var tape=$"p|{r}|{a}!%a~v;p|{a}|{b}!%b~v;m|{b}|{x}!%x~v;m|{x}|";
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedModuleObjects(r,tape));Assert.Equal(0,count);
    }
}
#endif

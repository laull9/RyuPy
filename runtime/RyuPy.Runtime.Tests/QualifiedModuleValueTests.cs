// 专用有序值现场；旧 ABI、身份相同的无证 store、失效 donor 与真实失败前缀分开。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections;
using System.Reflection;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class QualifiedModuleValueTests
{
    private static IDictionary Cache=>(IDictionary)typeof(PyModules).GetField("Cache",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
    [Theory][InlineData("ok")][InlineData("same-store")][InlineData("stale")][InlineData("missing")]
    [InlineData("prefix")][InlineData("old")][InlineData("wrong-abi")][InlineData("forged-owner")][InlineData("second-rhs")]
    public void ReadsOnceAndCommitsLeftToRight(string arm){
        string r="v"+Guid.NewGuid().ToString("N"),donor=r+".donor",recipe=arm=="second-rhs"?"=x~first+y~second":"=x~first+x~second";
        PyModule? escaped=null;var old=new PyList();
        PyModules.RegisterInstanceSourceLocated(donor,r,"donor.py",1,"/test/"+r+"/donor.py",false,c=>{
            if(arm!="missing")PyModuleInstances.StoreName(c,"x",PyNone.Instance);else PyModuleInstances.StoreName(c,"y",77L);
        });
        PyModules.RegisterInstanceSourceLocated(r,r,"__init__.py",1,"/test/"+r+"/__init__.py",true,c=>{
            escaped=(PyModule)Cache[r]!;
            if(arm=="prefix")PyModuleInstances.StoreName(c,"second",old);
            PyModuleInstances.ImportQualifiedSite(c,r,donor,0,"*");
            if(arm=="same-store")PyModuleInstances.StoreName(c,"x",PyNone.Instance);
            if(arm=="stale")((PyModule)Cache[donor]!).SetAttr("x",13L);
            if(arm=="wrong-abi")PyModuleInstances.ImportQualifiedSite(c,r,r,1,recipe);
            else PyModuleInstances.PublishQualifiedValueSite(c,r,r,1,recipe);
        });
        string tape=$"p|{r}|{donor}!*,{(arm=="forged-owner"?donor:r)}!{recipe};m|{donor}|";
        if(arm=="old"){Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedParentSearch(r,tape));Assert.Null(escaped);return;}
        if(arm is "forged-owner" or "second-rhs"){Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindQualifiedValueFlow(r,tape));Assert.Null(escaped);return;}
        PyModuleInstances.BindQualifiedValueFlow(r,tape);
        if(arm=="ok"){var result=PyModules.Import(r);Assert.Same(PyNone.Instance,result.GetAttr("first"));Assert.Same(PyNone.Instance,result.GetAttr("second"));return;}
        if(arm=="missing")Assert.Throws<PyNameError>(()=>PyModules.Import(r));else Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(r));
        Assert.False(PyModules.TryCached(r,out _));Assert.NotNull(escaped);
        if(arm=="prefix"){Assert.Same(PyNone.Instance,escaped!.GetAttr("first"));Assert.Same(old,escaped.GetAttr("second"));}
        else {Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("first"));Assert.Throws<PyAttributeError>(()=>escaped!.GetAttr("second"));}
    }
}
#endif

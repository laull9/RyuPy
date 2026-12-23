// 每个用例注册全新代码与包实例，核对拒绝发生在错误子模块执行/写入之前。
using System;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PackageStarChainTests
{
    private static void Register(string p,string name,bool owner,PyModuleExecute body)
    {
        string file=owner?"__init__.py":name[(p.Length+1)..]+".py";
        PyModules.RegisterInstanceSourceLocated(name,p,file,1,"/virtual/"+p+"/"+file,owner,body);
    }

    [Theory]
    [InlineData("reorder")]
    [InlineData("wrong-code")]
    [InlineData("duplicate")]
    [InlineData("parent-binding")]
    public void RejectsWrongOrderGenerationAndParentBinding(string kind)
    {
        string p="ch"+Guid.NewGuid().ToString("N"), a=p+".pre", b=p+".post";
        int n=0,m=0;
        Register(p,p,true,c=>{
            void Step(string s)=>PyModuleInstances.ImportPackageStarChain(c,p,s);
            if(kind=="reorder")Assert.Throws<PyNotImplementedError>(()=>Step(b));
            else {
                Step(a);
                if(kind=="wrong-code")Register(p,b,false,_=>m++);
                if(kind=="parent-binding")PyModuleInstances.StoreName(c,"post",new PyList([]));
                Assert.Throws<PyNotImplementedError>(()=>Step(kind=="duplicate"?a:b));
            }
            Assert.Throws<PyNotImplementedError>(()=>Step(a));
        });
        Register(p,a,false,c=>{n++;PyModuleInstances.StoreName(c,"which",17L);});
        Register(p,b,false,c=>{m++;PyModuleInstances.StoreName(c,"which",90L);});
        PyModuleInstances.BindPackageStarChain(p,a,b);
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindPackageStarPair(p,a));
        var pkg=PyModules.Import(p);
        Assert.Equal(kind=="reorder"?0:1,n);
        Assert.Equal(0,m); Assert.False(PyModules.TryCached(b,out _));
        if(n>0)Assert.Equal(17L,pkg.GetAttr("which"));
    }

    [Fact]
    public void ReentryPoisonIsCheckedBeforeAnyExportEvenWhenTheChildCatchesIt()
    {
        string p="rec"+Guid.NewGuid().ToString("N"),a=p+".a",b=p+".b";
        object? active=null; int entered=0;
        Register(p,p,true,c=>{
            active=c;
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarChain(c,p,a));
        });
        Register(p,a,false,c=>{
            entered++;
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarChain(active!,p,b));
            PyModuleInstances.StoreName(c,"not_written",7L);
        });
        Register(p,b,false,c=>throw new Exception("second source must not run"));
        PyModuleInstances.BindPackageStarChain(p,a,b);
        var module=PyModules.Import(p);
        Assert.Equal(1,entered);
        Assert.Throws<PyAttributeError>(()=>module.GetAttr("not_written"));
        Assert.False(PyModules.TryCached(b,out _));
    }

    [Fact]
    public void NewOwnerHasNewCursorButCannotReuseStaleContext()
    {
        string p="retry"+Guid.NewGuid().ToString("N"), a=p+".a", b=p+".b";
        object? stale=null; int i=0,j=0;
        Register(p,p,true,c=>{
            if(stale is not null)Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarChain(stale,p,b));
            PyModuleInstances.ImportPackageStarChain(c,p,a);
            if(stale is null){stale=c;throw new PyValueError("outside");}
            PyModuleInstances.ImportPackageStarChain(c,p,b);
        });
        Register(p,a,false,c=>{i++;PyModuleInstances.StoreName(c,"early",1L);});
        Register(p,b,false,c=>{j++;PyModuleInstances.StoreName(c,"late",2L);});
        PyModuleInstances.BindPackageStarChain(p,a,b);
        Assert.Throws<PyValueError>(()=>PyModules.Import(p));
        var fresh=PyModules.Import(p);
        Assert.Equal(1L,fresh.GetAttr("early")); Assert.Equal(2L,fresh.GetAttr("late"));
        Assert.Equal(1,i); Assert.Equal(1,j);
    }
}

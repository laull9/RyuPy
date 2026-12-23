// 实验包边的登记、父挂接、初始化代际与回入边界。拒绝不能执行无关源码或给旧字典写入。
using System;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PackageStarPairTests
{
    private static void Leaf(string p, PyModuleExecute body) => PyModules.RegisterInstanceSourceLocated(
        p+".leaf",p,"leaf.py",1,"/virtual/"+p+"/leaf.py",false,body);
    private static string Register(Action<object,string> package,Action<object,string> leaf)
    {
        string p="pk"+Guid.NewGuid().ToString("N");
        PyModules.RegisterInstanceSourceLocated(p,p,"__init__.py",1,"/virtual/"+p+"/__init__.py",true,c=>package(c,p));
        Leaf(p,c=>leaf(c,p));
        PyModuleInstances.BindPackageStarPair(p,p+".leaf");
        return p;
    }

    [Theory]
    [InlineData("parent-binding")]
    [InlineData("path")]
    [InlineData("source-code")]
    public void RebindingCannotLoadTheChild(string kind)
    {
        int starts=0;
        string p=Register((c,p)=>
        {
            if(kind=="source-code")Leaf(p,_=>starts++);
            else PyModuleInstances.StoreName(c,kind=="path"?"__path__":"leaf",new PyList([]));
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarPair(c,p,p+".leaf"));
        },(_,_)=>starts++);
        PyModules.Import(p);
        Assert.Equal(0,starts);
        Assert.False(PyModules.TryCached(p+".leaf",out _));
    }

    [Fact]
    public void StaleOwnerAndReentrantUnfinishedChildCannotWrite()
    {
        object? stale=null, active=null;
        PyModule? old=null;
        int count=0;
        string p=Register((ctx,p)=>
        {
            if(stale is null){stale=ctx;old=PyModules.Import(p);throw new PyValueError("retry");}
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarPair(stale,p,p+".leaf"));
            Assert.Equal(0,count);
            active=ctx;
            PyModuleInstances.ImportPackageStarPair(ctx,p,p+".leaf");
        },(ctx,p)=>
        {
            count++;
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarPair(active!,p,p+".leaf"));
            PyModuleInstances.StoreName(ctx,"value",7L);
        });
        Assert.Throws<PyValueError>(()=>PyModules.Import(p));
        Assert.False(PyModules.TryCached(p,out _));
        Assert.Equal(7L,PyModules.Import(p).GetAttr("value"));
        Assert.Throws<PyAttributeError>(()=>old!.GetAttr("value"));
        Assert.Equal(1,count);
    }
}

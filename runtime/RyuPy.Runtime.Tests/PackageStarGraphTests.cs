// 图测试刻意重复相同的已认证代码对象：不能靠“下一来源名相同”掩盖跳站或重放。
using System;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PackageStarGraphTests
{
    private static void Reg(string p,string n,bool owner,PyModuleExecute code){
        string f=owner?"__init__.py":n[(p.Length+1)..]+".py";
        PyModules.RegisterInstanceSourceLocated(n,p,f,1,"/virtual/"+p+"/"+f,owner,code);
    }
    [Theory]
    [InlineData("skip-same")]
    [InlineData("repeat-same")]
    [InlineData("replace-cold")]
    [InlineData("parent-binding")]
    public void RepeatedSourceCannotAuthorizeWrongPositionOrObject(string kind){
        string p="site"+Guid.NewGuid().ToString("N"),a=p+".a",b=p+".b";
        int left=0,right=0;
        Reg(p,p,true,c=>{
            void Step(string child,long i)=>PyModuleInstances.ImportPackageStarGraph(c,p,child,i);
            if(kind=="skip-same"){Assert.Throws<PyNotImplementedError>(()=>Step(a,1));return;}
            Step(a,0);
            if(kind=="repeat-same"){Assert.Throws<PyNotImplementedError>(()=>Step(a,0));return;}
            Step(a,1);
            if(kind=="replace-cold")Reg(p,b,false,_=>right++);
            else PyModuleInstances.StoreName(c,"b",new PyList([]));
            Assert.Throws<PyNotImplementedError>(()=>Step(b,2));
            Assert.Throws<PyNotImplementedError>(()=>Step(b,2));
        });
        Reg(p,a,false,c=>{left++;PyModuleInstances.StoreName(c,"preserved",17L);});
        Reg(p,b,false,c=>{right++;});
        PyModuleInstances.BindPackageStarGraph(p,string.Join(",",a,a,b,a));
        var pkg=PyModules.Import(p);
        Assert.Equal(kind=="skip-same"?0:1,left);Assert.Equal(0,right);
        if(left>0)Assert.Equal(17L,pkg.GetAttr("preserved"));
    }
    [Fact]
    public void UnfinishedSourcePoisonsOldCursorAndRetryRejectsOldContext(){
        string p="cycle"+Guid.NewGuid().ToString("N"),a=p+".a",b=p+".b";
        int opened=0;object? stale=null,active=null;
        Reg(p,p,true,c=>{
            active=c;
            if(stale is null){stale=c;PyModuleInstances.ImportPackageStarGraph(c,p,a,0);return;}
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarGraph(stale,p,a,0));
            PyModuleInstances.ImportPackageStarGraph(c,p,a,0);
            PyModuleInstances.ImportPackageStarGraph(c,p,b,1);
            PyModuleInstances.ImportPackageStarGraph(c,p,a,2);
        });
        Reg(p,a,false,c=>{
            opened++;
            Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarGraph(active!,p,a,0));
            PyModuleInstances.StoreName(c,"obtained",88L);
        });
        Reg(p,b,false,c=>PyModuleInstances.StoreName(c,"second",17L));
        PyModuleInstances.BindPackageStarGraph(p,string.Join(",",a,b,a));
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));
        Assert.False(PyModules.TryCached(p,out _));
        Assert.True(PyModules.TryCached(a,out _));
        var next=PyModules.Import(p);
        Assert.Equal(88L,next.GetAttr("obtained"));Assert.Equal(17L,next.GetAttr("second"));Assert.Equal(1,opened);
    }
}

// 两个不同接收方共享同一来源，注册/游标/父包均独立验证。
using System;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PackageStarDagTests
{
    private static string Root()=>"dag"+Guid.NewGuid().ToString("N");
    private static void Reg(string p,string n,PyModuleExecute execute)
    {
        string f=n==p?"__init__.py":n[(p.Length+1)..]+".py";
        PyModules.RegisterInstanceSourceLocated(n,p,f,1,"/virtual/"+p+"/"+f,n==p,execute);
    }
    [Theory]
    [InlineData("cycle")][InlineData("disconnected")][InlineData("undeclared")][InlineData("duplicate")][InlineData("wrong-child")]
    public void EntireGraphMustBeProvenBeforeAnyRegistration(string kind)
    {
        string p=Root(),a=p+".a",b=p+".b";
        int opened=0;
        Reg(p,p,c=>PyModuleInstances.ImportPackageStarDag(c,p,a,0));
        Reg(p,a,c=>{opened++;PyModuleInstances.ImportPackageStarDag(c,a,b,0);});
        Reg(p,b,c=>{opened++;PyModuleInstances.StoreName(c,"value",61L);});
        string invalid=kind switch{
            "cycle"=>$"{p}|{a};{a}|{b};{b}|{a}",
            "disconnected"=>$"{p}|{a};{a}|;{b}|",
            "undeclared"=>$"{p}|{a};{a}|{b}",
            "duplicate"=>$"{p}|{a};{a}|;{a}|",
            _=>$"{p}|{a};{a}|{p}.foreign.nested"
        };
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindPackageStarDag(p,invalid));
        Assert.Equal(0,opened);
        PyModuleInstances.BindPackageStarDag(p,$"{p}|{a};{a}|{b};{b}|");
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindPackageStarGraph(p,a));
        Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.BindOrderedStarPlan(p,a+","+b));
        Assert.Equal(61L,PyModules.Import(p).GetAttr("value"));Assert.Equal(2,opened);
    }

    [Theory][InlineData("wrong-owner")][InlineData("skip")][InlineData("replace")][InlineData("parent")]
    public void WrongSiblingCannotConsumeAnotherIssuerOrRedirectChild(string kind)
    {
        string p=Root(),a=p+".a",b=p+".b";int fresh=0,foreign=0;object? parent=null;
        Reg(p,p,c=>{parent=c;PyModuleInstances.ImportPackageStarDag(c,p,a,0);});
        Reg(p,a,c=>{
            if(kind=="replace")Reg(p,b,_=>foreign++);
            if(kind=="parent")PyModuleInstances.StoreName(parent!,"b",77L);
            PyModuleInstances.ImportPackageStarDag(c,kind=="wrong-owner"?p:a,b,kind=="skip"?1:0);
        });
        Reg(p,b,_=>fresh++);
        PyModuleInstances.BindPackageStarDag(p,$"{p}|{a};{a}|{b};{b}|");
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));
        Assert.Equal(0,fresh);Assert.Equal(0,foreign);
        Assert.False(PyModules.TryCached(a,out _));Assert.False(PyModules.TryCached(p,out _));
    }
    [Fact]
    public void IndirectUndeclaredImportCannotRunOrBeSwallowed()
    {
        string p=Root(),a=p+".a",outside=Root();int opened=0;
        Reg(outside,outside,_=>opened++);
        Reg(p,p,c=>PyModuleInstances.ImportPackageStarDag(c,p,a,0));
        Reg(p,a,c=>Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(outside)));
        PyModuleInstances.BindPackageStarDag(p,$"{p}|{a};{a}|");
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));
        Assert.False(PyModules.TryCached(outside,out _));Assert.Equal(0,opened);
        PyModules.Import(outside);Assert.Equal(1,opened);
    }
    [Fact]
    public void SkippedEndOfSiblingProgramCannotBePublished()
    {
        string p=Root(),a=p+".a",b=p+".b";
        Reg(p,p,c=>PyModuleInstances.ImportPackageStarDag(c,p,a,0));
        Reg(p,a,c=>PyModuleInstances.StoreName(c,"partial",3L));
        Reg(p,b,_=>throw new Exception("unused"));
        PyModuleInstances.BindPackageStarDag(p,$"{p}|{a};{a}|{b};{b}|");
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(p));
        Assert.False(PyModules.TryCached(a,out _));Assert.False(PyModules.TryCached(p,out _));
    }
    [Fact]
    public void PerReceiverHasSeparateOrdinalAndStaleContextCannotAdvanceNewInstance()
    {
        string p=Root(),a=p+".a",b=p+".b";object? previous=null;int init=0;
        Reg(p,p,c=>{PyModuleInstances.ImportPackageStarDag(c,p,a,0);PyModuleInstances.ImportPackageStarDag(c,p,b,1);});
        Reg(p,a,c=>{
            if(previous is not null)Assert.Throws<PyNotImplementedError>(()=>PyModuleInstances.ImportPackageStarDag(previous,a,b,0));
            var old=previous;previous=c;
            PyModuleInstances.ImportPackageStarDag(c,a,b,0);
            if(old is null)throw new PyValueError("retry");
            PyModuleInstances.StoreName(c,"src",12L);
        });
        Reg(p,b,c=>{init++;PyModuleInstances.StoreName(c,"v",19L);});
        PyModuleInstances.BindPackageStarDag(p,$"{p}|{a},{b};{a}|{b};{b}|");
        Assert.Throws<PyValueError>(()=>PyModules.Import(p));
        var obj=PyModules.Import(p);
        Assert.Equal(12L,obj.GetAttr("src")); Assert.Equal(19L,obj.GetAttr("v"));Assert.Equal(1,init);
        Assert.Throws<PyAttributeError>(()=>obj.GetAttr("b"));
    }
}

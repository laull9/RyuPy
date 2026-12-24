using System;
using System.Collections.Generic;
using System.Linq;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyLegacyDeletionFlowStarTests
{
    private static Dictionary<string,object?> Register(string name,Action<Dictionary<string,object?>> body)
    {
        var fields=new Dictionary<string,object?>();
        PyModules.RegisterSourceLocated(name,"","unit.py",1,SourceImportFixture.Location(name,false),
            false,false,()=>{fields.Clear();body(fields);},
            k=>fields.TryGetValue(k,out var v)?v:throw new PyAttributeError(k),(_,k,v)=>fields[k]=v);
        return fields;
    }
    private static void Put(string owner,Dictionary<string,object?> fields,string key,object? value)
    {
        fields[key]=value;
        PyModules.RecordFlowStar(owner,key);
    }
    private static void Delete(string owner,Dictionary<string,object?> fields,string key)
    {
        Assert.True(fields.Remove(key));
        PyModules.RecordDeletionFlowStar(owner,key);
    }

    [Fact]
    public void RemovalThenReinsertionUsesNewPositionAndWarmCurrentValues()
    {
        string source=SourceImportFixture.Unique(), left=SourceImportFixture.Unique(), right=SourceImportFixture.Unique();
        object old=new(), next=new(), warm=new(); int runs=0;
        Register(source,fields=>{
            runs++; PyModules.OpenDeletionFlowStar(source);
            Put(source,fields,"a",old);
            Put(source,fields,"b",PyNone.Instance);
            Delete(source,fields,"a");
            Put(source,fields,"discard",1L);
            Delete(source,fields,"discard");
            Put(source,fields,"a",next);
        });
        var l=Register(left,_=>PyModules.ImportDeletionFlowStar(left,source,"",false,["b","a"]));
        var r=Register(right,_=>PyModules.ImportDeletionFlowStar(right,source,"",false,["b","a"]));
        PyModules.Import(left);
        var saved=PyModules.Import(source);
        Assert.Equal(["b","a"],l.Keys.ToArray());
        Assert.Same(next,l["a"]);
        saved.SetAttr("a",warm);
        PyModules.Import(right);
        Assert.Equal(["b","a"],r.Keys.ToArray());
        Assert.Same(warm,r["a"]);
        Assert.Same(next,l["a"]);
        Assert.Same(PyNone.Instance,r["b"]);
        Assert.Same(saved,PyModules.Import(source));
        Assert.Equal(1,runs);
        Assert.Throws<PyAttributeError>(()=>saved.GetAttr("discard"));
    }

    [Fact]
    public void FailureAfterDeletionDoesNotCarryAnOldPublicationGeneration()
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        int attempts=0;
        Register(source,fields=>{
            PyModules.OpenDeletionFlowStar(source);
            Put(source,fields,"a",1L);
            Put(source,fields,"b",2L);
            Delete(source,fields,"a");
            if (++attempts==1) throw new PyValueError("retry");
            Put(source,fields,"a",3L);
        });
        var f=Register(target,_=>PyModules.ImportDeletionFlowStar(target,source,"",false,["b","a"]));
        Assert.Throws<PyValueError>(()=>PyModules.Import(target));
        Assert.False(SourceImportFixture.Cached(source));Assert.False(SourceImportFixture.Cached(target));
        Assert.Empty(f);
        PyModules.Import(target);
        Assert.Equal(2,attempts);Assert.Equal(["b","a"],f.Keys.ToArray());
        Assert.Equal(3L,f["a"]);
    }

    [Theory]
    [InlineData("bound")]
    [InlineData("unpublished")]
    [InlineData("old-open")]
    [InlineData("old-import")]
    [InlineData("wrong-order")]
    [InlineData("warm-extra")]
    [InlineData("protocol")]
    [InlineData("reentry")]
    public void RejectsUnverifiedDeletionOrOtherModesBeforeTargetWrites(string change)
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        Register(source,fields=>{
            if(change=="old-open")PyModules.OpenFlowStar(source);else PyModules.OpenDeletionFlowStar(source);
            Put(source,fields,"a",1L);Put(source,fields,"b",2L);
            if(change=="bound")PyModules.RecordDeletionFlowStar(source,"a");
            if(change=="unpublished")PyModules.RecordDeletionFlowStar(source,"unknown");
            Delete(source,fields,"a");
            Put(source,fields,"a",3L);
            if(change=="protocol")
            {
                Assert.True(PyModules.TryCached(source,out var live));
                live.SetAttr("__dir__",PyNone.Instance);
            }
            if(change=="reentry")PyModules.Import(source);
        });
        var f=Register(target,_=>{
            if(change=="old-import")PyModules.ImportFlowStar(target,source,"",false,["b","a"]);
            else PyModules.ImportDeletionFlowStar(target,source,"",false,change=="wrong-order"?["a","b"]:["b","a"]);
        });
        if(change=="warm-extra")PyModules.Import(source).SetAttr("extra",9L);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(target));
        Assert.Empty(f);Assert.False(SourceImportFixture.Cached(target));
    }
}

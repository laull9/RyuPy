using System;
using System.IO;
using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyPackageFlowReceiverTests
{
    private sealed class Scope : IDisposable
    {
        internal string Root { get; } = "packageflow_" + Guid.NewGuid().ToString("N");
        internal string Dir { get; }
        internal string Leaf => Root + ".leaf";
        internal Scope()
        {
            Dir = Path.Combine(Path.GetTempPath(), Root, Root);
            Directory.CreateDirectory(Dir);
        }
        internal sealed record Unit(PyModuleInit Init, PyModuleGet Get, Dictionary<string,object?> Fields);
        internal Unit Add(string name, bool package, Action<Dictionary<string,object?>> body)
        {
            var fields=new Dictionary<string,object?>(StringComparer.Ordinal);
            string file=Path.Combine(Dir,package?"__init__.py":"leaf.py");
            File.WriteAllText(file,"# actual source location\n");
            PyModuleInit init=()=>{
                fields.Clear();
                foreach (var key in new[]{"__spec__","__loader__","__cached__"})
                    fields[key]=PyModules.ModuleMetadata(name,key);
                if (package) fields["__path__"]=PyModules.ModuleMetadata(name,"__path__");
                fields["__name__"]=name;
                fields["__package__"]=Root;
                fields["__file__"]=PyModules.ModuleFile(name);
                body(fields);
            };
            PyModuleGet get=key=>fields.TryGetValue(key,out var value)?value:throw new PyAttributeError(key);
            PyModules.RegisterSourceLocated(name,Root,Path.GetFileName(file),1,file,true,package,init,get,
                (_,key,value)=>fields[key]=value);
            return new Unit(init,get,fields);
        }
        public void Dispose()=>Directory.Delete(Path.GetDirectoryName(Dir)!,true);
    }

    [Fact]
    public void RetryOwnerUsesSameWarmSourceWithoutReattachingTheOrphan()
    {
        using var s=new Scope();
        int runs=0, attempts=0;
        object value=new();
        var child=s.Add(s.Leaf,false,fields=>{
            runs++;
            PyModules.OpenAnnotationFlowStar(s.Leaf);
            fields["key"]=value;
            PyModules.RecordFlowStar(s.Leaf,"key");
        });
        Scope.Unit? owner=null;
        owner=s.Add(s.Root,true,fields=>{
            fields["key"]="initial";
            PyModules.ImportPackageFlowStar(s.Root,10,"leaf",1,["key"],owner!.Get);
            Assert.Same(value,fields["key"]);
            if (++attempts==1) throw new PyValueError("retry owner");
        });
        PyModules.SealPackageFlowSite(s.Root,owner.Init,10,s.Leaf,child.Init,3);
        Assert.Throws<PyValueError>(()=>PyModules.Import(s.Root));
        Assert.False(PyModules.TryCached(s.Root,out _));
        Assert.True(PyModules.TryCached(s.Leaf,out var saved));
        var retried=PyModules.Import(s.Root);
        Assert.Same(saved,PyModules.Import(s.Leaf));
        Assert.Same(value,retried.GetAttr("key"));
        Assert.Throws<PyAttributeError>(()=>retried.GetAttr("leaf"));
        Assert.Equal(1,runs);
        Assert.Equal(2,attempts);
    }

    [Theory]
    [InlineData("named-only")]
    [InlineData("wrong-getter")]
    [InlineData("wrong-site")]
    [InlineData("stale-source")]
    [InlineData("source-re-register-during")]
    [InlineData("wrong-mode")]
    [InlineData("wrong-keys")]
    [InlineData("owner-reentry")]
    public void NewSiteNeverBorrowsANamedStampOrPublishesThroughAnUnprovenOwner(string change)
    {
        using var s=new Scope();
        int runs=0, replacements=0;
        PyModule? oldSource=null;
        var child=s.Add(s.Leaf,false,fields=>{
            runs++;
            if (change=="wrong-mode") PyModules.OpenFlowStar(s.Leaf);
            else PyModules.OpenAnnotationFlowStar(s.Leaf);
            if (change=="owner-reentry") PyModules.Import(s.Root);
            fields["key"]=17L;
            PyModules.RecordFlowStar(s.Leaf,"key");
            if (change=="source-re-register-during")
            {
                Assert.True(PyModules.TryCached(s.Leaf,out oldSource));
                s.Add(s.Leaf,false,_=>replacements++);
            }
        });
        Scope.Unit? owner=null;
        owner=s.Add(s.Root,true,fields=>{
            fields["key"]="initial";
            PyModuleGet getter=change=="wrong-getter"?(_=>throw new InvalidOperationException("not the defining getter")):owner!.Get;
            PyModules.ImportPackageFlowStar(s.Root,change=="wrong-site"?11:10,"leaf",1,
                change=="wrong-keys"?["other"]:["key"],getter);
        });
        if (change=="named-only")
        {
            PyModules.SealHardNamedSource(s.Root,owner.Init);
            PyModules.SealHardNamedSource(s.Leaf,child.Init);
        }
        else PyModules.SealPackageFlowSite(s.Root,owner.Init,10,s.Leaf,child.Init,3);
        if (change=="stale-source") s.Add(s.Leaf,false,_=>replacements++);
        var error=Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(s.Root));
        if (change=="source-re-register-during")
        {
            Assert.Contains("package flow source or receiver changed",error.Message);
            Assert.True(PyModules.TryCached(s.Leaf,out var stillCached));
            Assert.Same(oldSource,stillCached);
        }
        Assert.Equal("initial",owner.Fields["key"]);
        Assert.False(PyModules.TryCached(s.Root,out _));
        Assert.Equal(change is "wrong-mode" or "wrong-keys" or "owner-reentry" or "source-re-register-during"?1:0,runs);
        Assert.Equal(0,replacements);
    }
}

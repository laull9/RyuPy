using System;
using System.IO;
using System.Collections.Generic;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyHardNamedFromListTests
{
    private sealed class Scope : IDisposable
    {
        internal readonly string Root = "named_" + Guid.NewGuid().ToString("N");
        internal readonly string Dir;
        internal Scope() { Dir = Path.Combine(Path.GetTempPath(), Root); Directory.CreateDirectory(Path.Combine(Dir, Root)); }
        internal readonly Dictionary<string,object?> Parent = new(StringComparer.Ordinal);
        internal void Add(string name, bool pkg, Dictionary<string,object?> fields, Action? body=null, bool seal=true)
        {
            var file = pkg ? Path.Combine(Dir,Root,"__init__.py") : Path.Combine(Dir,Root,name.Split('.')[^1]+".py");
            File.WriteAllText(file, "# real source placement\n");
            PyModuleInit init=() => {
                foreach (string key in new[]{"__spec__","__loader__","__cached__","__path__"})
                    fields[key]=PyModules.ModuleMetadata(name,key);
                fields["__name__"]=name; fields["__file__"]=PyModules.ModuleFile(name); body?.Invoke();
            };
            PyModules.RegisterSourceLocated(name,Root,Path.GetFileName(file),1,file,true,pkg,init,
                k=>fields.TryGetValue(k,out var v)?v:throw new PyAttributeError(k),(_,k,v)=>fields[k]=v);
            if (seal) PyModules.SealHardNamedSource(name,init);
        }
        public void Dispose()=>Directory.Delete(Dir,true);
    }
    [Fact]
    public void PrepareErrorsDoNotAssignAndRetryReadsLiveParentPerItem()
    {
        using var s=new Scope(); int calls=0;
        s.Add(s.Root,true,s.Parent,()=>s.Parent["first"]="old");
        s.Add(s.Root+".late",false,new(),()=>{s.Parent["first"]=++calls;if(calls==1)throw new PyValueError("before bind");});
        object? first="sentinel",last="sentinel";
        void Assign(){
            var site=PyModules.PrepareHardNamedFromList(s.Root,["first","late"],["first"]);
            first=PyModules.ReadHardNamedFromList(site,"first");
            last=PyModules.ReadHardNamedFromList(site,"late");
        }
        Assert.Throws<PyValueError>(Assign);Assert.Equal("sentinel",first);Assert.Equal("sentinel",last);
        Assert.False(PyModules.TryCached(s.Root+".late",out _)); Assign();Assert.Equal(2,first);
        Assert.True(PyModules.TryCached(s.Root+".late",out var child));Assert.Same(child,last);
        var miss=PyModules.PrepareHardNamedFromList(s.Root,["first","missing"],["first","missing"]);
        Assert.Equal(2,PyModules.ReadHardNamedFromList(miss,"first"));
        Assert.Throws<PyImportError>(()=>PyModules.ReadHardNamedFromList(miss,"missing"));
    }
    [Fact]
    public void NoneShadowsSourceAndDuplicatesReadActualBindings()
    {
        using var s=new Scope();s.Add(s.Root,true,s.Parent,()=>s.Parent["leaf"]=PyNone.Instance);int n=0;
        s.Add(s.Root+".leaf",false,new(),()=>n++);
        var receipt=PyModules.PrepareHardNamedFromList(s.Root,["leaf","leaf"],[]);
        Assert.Same(PyNone.Instance,PyModules.ReadHardNamedFromList(receipt,"leaf"));
        s.Parent["leaf"]=17L;Assert.Equal(17L,PyModules.ReadHardNamedFromList(receipt,"leaf"));Assert.Equal(0,n);
        Assert.Throws<PyRuntimeError>(()=>PyModules.ReadHardNamedFromList(receipt,"leaf"));
    }
    [Fact]
    public void ReplacedChildBeforePreparationRetainsOldReadOrderAndNoBorrowedOwnership()
    {
        using var s=new Scope(); s.Add(s.Root,true,s.Parent,()=>s.Parent["v"]="old");
        s.Add(s.Root+".child",false,new()); s.Add(s.Root+".child",false,new(),()=>s.Parent["v"]="late",seal:false);
        var site=PyModules.PrepareHardNamedFromList(s.Root,["v","child"],["v"]);
        Assert.Equal("old",PyModules.ReadHardNamedFromList(site,"v"));
        Assert.IsType<PyModule>(PyModules.ReadHardNamedFromList(site,"child")); Assert.Equal("late",s.Parent["v"]);
    }
    [Fact]
    public void DottedAliasChecksRegistrationAfterRunningParentBeforeRunningChild()
    {
        using var s=new Scope();int old=0,replaced=0;
        s.Add(s.Root,true,s.Parent,()=>s.Add(s.Root+".tail",false,new(),()=>replaced++,seal:false));
        s.Add(s.Root+".tail",false,new(),()=>old++);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.ImportHardDottedAlias(s.Root+".tail"));
        Assert.Equal(0,old);Assert.Equal(0,replaced);Assert.False(PyModules.TryCached(s.Root+".tail",out _));
    }
    [Fact]
    public void DottedAliasLoadsAuthenticChildBeforeReadingCurrentPublicValue()
    {
        using var s=new Scope();int calls=0;
        s.Add(s.Root,true,s.Parent);s.Add(s.Root+".tail",false,new(),()=>calls++);
        Assert.IsType<PyModule>(PyModules.ImportHardDottedAlias(s.Root+".tail"));
        s.Parent["tail"]=PyNone.Instance;
        Assert.Same(PyNone.Instance,PyModules.ImportHardDottedAlias(s.Root+".tail"));
        Assert.Equal(1,calls);
    }
    [Fact]
    public void NewPhysicalCandidateNeverBecomesProvenNegative()
    {
        using var s=new Scope();s.Add(s.Root,true,s.Parent,()=>s.Parent["v"]=3L);
        File.WriteAllBytes(Path.Combine(s.Dir,s.Root,"external.abi3.so"),[]);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.PrepareHardNamedFromList(s.Root,["v","external"],["v","external"]));
    }
    [Fact]
    public void RenamedOwnerAfterEarlierLoadCannotUseStaleChildProof()
    {
        using var s=new Scope();s.Add(s.Root,true,s.Parent);
        s.Add(s.Root+".switch",false,new(),()=>s.Parent["__name__"]="moved");int reads=0;
        s.Add(s.Root+".later",false,new(),()=>reads++);
        Assert.Throws<PyNotImplementedError>(()=>PyModules.PrepareHardNamedFromList(s.Root,["switch","later"],[]));
        Assert.True(PyModules.TryCached(s.Root+".switch",out _));Assert.Equal(0,reads);
    }
}

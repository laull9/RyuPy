using System;
using System.IO;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyHardRelativeFromListTests
{
    [Fact]
    public void NameCannotSubstituteANewGetterForAnOldFunctionOrGrantAnOutsideTarget()
    {
        string root="relative_"+Guid.NewGuid().ToString("N");
        string dir=Path.Combine(Path.GetTempPath(),root); Directory.CreateDirectory(dir);
        string file=Path.Combine(dir,"reader.py"); File.WriteAllText(file,"# real closed unit\n");
        string name=root+".reader";int original=0,decoy=0,second=0;
        object? Get(ref int n,string key) { n++; return key switch {
            "__package__"=>root, "__spec__"=>PyNone.Instance, _=>throw new PyAttributeError(key) }; }
        PyModuleGet get=k=>Get(ref original,k), forged=k=>Get(ref decoy,k), replacement=k=>Get(ref second,k);
        void Add(PyModuleGet getter){
            PyModuleInit init=()=>{};
            PyModules.RegisterSourceLocated(name,root,name+".py",1,file,true,false,init,getter,(_,_,_)=>{});
            PyModules.SealHardNamedSource(name,init);
        }
        void Attempt(PyModuleGet getter)=>PyModules.PrepareHardRelativeFromList(name,"leaf",1,["v"],"",getter);
        try {
            Add(get);
            Assert.Throws<PyNotImplementedError>(()=>Attempt(forged));
            Assert.Equal(0,original+decoy);
            Assert.Throws<PyNotImplementedError>(()=>Attempt(get));
            Assert.Equal(2,original); // exact globals read, no target certificate
            Add(replacement);
            Assert.Throws<PyNotImplementedError>(()=>Attempt(get));
            Assert.Equal(2,original); Assert.Equal(0,second);
            Assert.Throws<PyNotImplementedError>(()=>Attempt(replacement));
            Assert.Equal(2,second);
        } finally { Directory.Delete(dir,true); }
    }
    [Fact]
    public void ParentThatReplacesAnUnexecutedChildCannotRunEitherStaleOrNewDelegate()
    {
        string root="relchain_"+Guid.NewGuid().ToString("N");
        string dir=Path.Combine(Path.GetTempPath(),root); Directory.CreateDirectory(dir);
        string caller=root+"_reader", child=root+".unit"; int oldRuns=0,newRuns=0;
        string FileAt(string part){var f=Path.Combine(dir,part);File.WriteAllText(f,"# source\n");return f;}
        string pfile=FileAt("__init__.py"), cfile=FileAt("unit.py"), rfile=FileAt("reader.py");
        PyModuleGet reader=k=>k switch { "__package__"=>root, "__spec__"=>PyNone.Instance, _=>throw new PyAttributeError(k) };
        void Add(string name,bool package,string f,PyModuleGet get,PyModuleInit init,bool seal){
            PyModules.RegisterSourceLocated(name,package?name:root,Path.GetFileName(f),1,f,true,package,init,get,(_,_,_)=>{});
            if(seal)PyModules.SealHardNamedSource(name,init);
        }
        PyModuleGet empty=k=>throw new PyAttributeError(k);
        try {
            Add(caller,false,rfile,reader,()=>{},true);
            Add(child,false,cfile,empty,()=>oldRuns++,true);
            Add(root,true,pfile,empty,()=>Add(child,false,cfile,empty,()=>newRuns++,false),true);
            Assert.Throws<PyNotImplementedError>(()=>PyModules.PrepareHardRelativeFromList(caller,"unit",1,["x"],child+"\t",reader));
            Assert.True(PyModules.TryCached(root,out _));
            Assert.False(PyModules.TryCached(child,out _)); Assert.Equal(0,oldRuns+newRuns);
        } finally { Directory.Delete(dir,true); }
    }

}

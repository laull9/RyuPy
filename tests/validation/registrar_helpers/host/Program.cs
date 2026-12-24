// Test-only process observes actual exact compiled runtime registry; never a generated product API.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using RyuPy.Runtime;
static class Program
{
    static IDictionary Field(string name) =>
        (IDictionary)(typeof(PyModules).GetField(name, BindingFlags.NonPublic|BindingFlags.Static)?.GetValue(null)
        ?? throw new Exception("missing actual registry field " + name));
    static string[] Keys(string name) => Field(name).Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
    static void Main(string[] args)
    {
        if (args.Length != 1) throw new Exception("expected startup mode");
        var observer=args[0].StartsWith("order-")?new Observer():null;
        if (Field("Registry").Count != 0 || Field("Cache").Count != 0 || PyProvider.Current is not null) throw new Exception("not fresh");
        if(observer is not null) PyProvider.Install(observer);
        if (args[0] is "base" or "order-base") PySystem.InitializeCompiledBase("registry-census.py", []);
        else if(args[0] is "full" or "order-full") PySystem.Initialize("registry-census.py", []);
        else if(args[0]=="closed") { PySystem.InitializeClosedNativeCore("registry-census.py", []); PySystem.RegisterClosedNativeMath(); PySystem.FinishClosedNativeRegistration(); }
        else throw new Exception("unknown mode");
        var before=Keys("Registry");var cache=Keys("Cache");
        var abs=new Dictionary<string,string>();
        foreach(var name in new[]{"registry_absent_probe","registry_absent_probe.child","backports","backports.functools_lru_cache"})
        {
            try{ _=PyModules.ImportAttr(name,"marker"); abs[name]="UNEXPECTED_SUCCESS"; }
            catch(PyModuleNotFoundError e){abs[name]=e.GetType().Name+":"+e.Message;}
        }
        if (!before.SequenceEqual(Keys("Registry"))) throw new Exception("missing imports changed registry");
        var identities=new Dictionary<string,bool>();
        if(args[0]!="closed"){
            identities["os.path"]=ReferenceEquals(PyModules.Import("os").GetAttr("path"),PyModules.Import("os.path"));
            identities["collections.abc"]=ReferenceEquals(PyModules.Import("collections").GetAttr("abc"),PyModules.Import("collections.abc"));
            foreach(var member in new[]{("functools","lru_cache"),("re","compile"),("__future__","division")}){
                var m=PyModules.Import(member.Item1);
                identities[member.Item1+"."+member.Item2]=ReferenceEquals(m.GetAttr(member.Item2),m.GetAttr(member.Item2));
            }
            if(identities.Values.Any(v=>!v)) throw new Exception("actual registry export identity changed");
        }
        if(observer is not null) PyProvider.Remove(observer);
        Console.WriteLine(JsonSerializer.Serialize(new { mode=args[0], registry=before, cache, absence=abs, identities, registration_order=observer?.Names, init_order=observer?.Initialized, uuid_type=typeof(PyModules).Assembly.GetType("RyuPy.Runtime.PyUuid") is not null }));
    }
    private sealed class Observer : IPyModuleProvider {
        internal readonly List<string> Names=new();
        internal readonly List<string> Initialized=new();
        public bool Owns(string name)=>false;
        public object? SystemAttribute(string name)=>null;
        public PyModule Import(string name)=>throw new PyModuleNotFoundError(name);
        public void Registered(string name)=>Names.Add(name);
        public void Initializing(PyModule module)=>Initialized.Add(module.Name);
        public void Failed(string name){}
    }
}

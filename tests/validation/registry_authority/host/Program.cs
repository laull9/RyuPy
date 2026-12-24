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
        if (Field("Registry").Count != 0 || Field("Cache").Count != 0 || PyProvider.Current is not null) throw new Exception("not fresh");
        if (args[0]=="base") PySystem.InitializeCompiledBase("registry-census.py", []);
        else if(args[0]=="full") PySystem.Initialize("registry-census.py", []);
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
        Console.WriteLine(JsonSerializer.Serialize(new { mode=args[0], registry=before, cache, absence=abs, uuid_type=typeof(PyModules).Assembly.GetType("RyuPy.Runtime.PyUuid") is not null }));
    }
}

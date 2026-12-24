// Test-only host ABI; no generated source plan and no broader application admission.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using RyuPy.Runtime;

static class Program
{
    static void Check(bool x){if(!x) throw new Exception("closed grouped startup contract");}
    static void Reject(Action action){bool bad=false;try{action();}catch(PyRuntimeError){bad=true;}Check(bad);}
    static string[] Registry(){
        var d=(IDictionary)typeof(PyModules).GetField("Registry",BindingFlags.Static|BindingFlags.NonPublic)!.GetValue(null)!;
        return d.Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
    }
    static void Exact(params string[] expected)=>Check(Registry().SequenceEqual(expected.OrderBy(x=>x,StringComparer.Ordinal)));
    static void Missing(string name){bool failed=false;try{_ = PyModules.Import(name);}catch(PyModuleNotFoundError){failed=true;}Check(failed);}
    static void Start()=>PySystem.InitializeClosedNativeCorePlan("group-host.py",[]);
    static void RegisterOriginalUnion()
    {
        Start();
        PySystem.RegisterClosedNativePlanRegexTextWrap();
        PySystem.RegisterClosedNativePlanCollections();
        PySystem.RegisterClosedNativePlanTypes();
        PySystem.RegisterClosedNativePlanFunctools();
        PySystem.RegisterClosedNativePlanContextTyping();
        PySystem.RegisterClosedNativePlanFuture();
        PySystem.RegisterClosedNativePlanDateTime();
        PySystem.RegisterClosedNativePlanString();
        PySystem.RegisterClosedNativePlanWarnings();
        PySystem.RegisterClosedNativePlanOs();
        PySystem.FinishClosedNativeRegistrationPlan(4093);
    }
    static void Main(string[] args)
    {
        switch(args[0]){
            case "union":
                RegisterOriginalUnion();
                Exact("sys","builtins","re","textwrap","collections","collections.abc","types","functools","contextlib","typing","__future__","datetime","string","warnings","os","os.path");
                Check(ReferenceEquals(PyModules.Import("os").GetAttr("path"),PyModules.Import("os.path")));
                Check(ReferenceEquals(PyModules.Import("collections").GetAttr("abc"),PyModules.Import("collections.abc")));
                Missing("sqlite3");Missing("math");Missing("importlib");
                Reject(PySystem.RegisterClosedNativePlanMath);
                Reject(()=>PySystem.Initialize("again.py",[]));
                break;
            case "order":
                Start();Exact("sys","builtins");
                Reject(PySystem.RegisterClosedNativePlanContextTyping);
                Exact("sys","builtins");
                PySystem.RegisterClosedNativePlanCollections();
                PySystem.RegisterClosedNativePlanContextTyping();
                Reject(PySystem.RegisterClosedNativePlanCollections);
                Reject(PySystem.RegisterClosedNativePlanRegexTextWrap);
                PySystem.RegisterClosedNativePlanFuture();
                Reject(PySystem.RegisterClosedNativeMath);
                Reject(PySystem.FinishClosedNativeRegistration);
                Reject(()=>PySystem.FinishClosedNativeRegistrationPlan(129));
                PySystem.FinishClosedNativeRegistrationPlan(201);
                Exact("sys","builtins","collections","collections.abc","contextlib","typing","__future__");
                break;
            case "math":
                Start();PySystem.RegisterClosedNativePlanMath();PySystem.RegisterClosedNativePlanFuture();
                PySystem.FinishClosedNativeRegistrationPlan(131);Exact("sys","builtins","math","__future__");
                break;
            case "legacy":
                PySystem.InitializeClosedNativeCore("legacy.py",[]);
                Reject(PySystem.RegisterClosedNativePlanFuture);
                PySystem.RegisterClosedNativeMath();PySystem.FinishClosedNativeRegistration();Exact("sys","builtins","math");
                break;
            case "fresh":
                Reject(PySystem.RegisterClosedNativePlanFuture);Exact();
                Start();PySystem.RegisterClosedNativePlanFuture();PySystem.FinishClosedNativeRegistrationPlan(129);
                Exact("sys","builtins","__future__");
                break;
            case "extra":
                Start();PyModules.RegisterNative("unexpected",new Dictionary<string,object?>());
                Reject(PySystem.RegisterClosedNativePlanFuture);Reject(PySystem.FinishClosedNativeRegistration);
                Reject(()=>PySystem.FinishClosedNativeRegistrationPlan(1));
                Exact("sys","builtins","unexpected");
                break;
            case "replacement":
                Start();PyModules.RegisterNative("builtins",new Dictionary<string,object?>());
                // Same count but actual Registry registration object changed.
                Reject(PySystem.RegisterClosedNativePlanFuture);Exact("sys","builtins");break;
            case "provider":
                Start();var provider=new Observer();PyProvider.Install(provider);
                Reject(PySystem.RegisterClosedNativePlanFuture);PyProvider.Remove(provider);
                PySystem.RegisterClosedNativePlanFuture();PySystem.FinishClosedNativeRegistrationPlan(129);
                break;
            default:throw new Exception("unknown mode");
        }
        Console.WriteLine("grouped-abi-ok");
    }
    private sealed class Observer:IPyModuleProvider {
        public bool Owns(string name)=>false;
        public object? SystemAttribute(string name)=>null;
        public PyModule Import(string name)=>throw new PyModuleNotFoundError(name);
        public void Registered(string name){}
        public void Initializing(PyModule module){}
        public void Failed(string name){}
    }
}

// Actual own runtime's selected native effect identities. This is a
// contract witness, not source admission or a complete CLR callgraph proof.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.Json;
using RyuPy.Runtime;
static class Program {
    const BindingFlags Flags=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
    static void Required(bool b,string label){if(!b)throw new Exception(label);}
    static IDictionary Registry()=>(IDictionary)typeof(PyModules).GetField("Registry",Flags)!.GetValue(null)!;
    static object? Call(object? fn,params object?[] args)=>PyOps.CallValue(fn,args,[],[]);
    static object? Member(object? obj,string name)=>PyObject.GetAttr(obj,name);
    static object? Method(object? obj,string name,params object?[] values)=>Call(PyOps.PrepareMethod(obj,name),values);
    static string Names(object? fn,string owner){
        var function=(PyFunction)fn!;
        var bt=typeof(PyFunction);var body=(Delegate?)(bt.GetProperty("Body",Flags)?.GetValue(function)??bt.GetField("Body",Flags)?.GetValue(function));
        Required(body is not null&&body.Target is not null,"native body target actual");
        var d=body!.Target!.GetType().GetFields(Flags).Where(x=>typeof(Delegate).IsAssignableFrom(x.FieldType)).Select(x=>(Delegate?)x.GetValue(body.Target)).Where(x=>x is not null).Single()!;
        Required(d.Method.DeclaringType?.FullName?.StartsWith("RyuPy.Runtime."+owner+"+",StringComparison.Ordinal)==true,"actual native function owner "+d.Method.DeclaringType);
        return d.Method.DeclaringType!.FullName+"::"+d.Method.Name+" token="+d.Method.MetadataToken.ToString();
    }
    static void Main(string[] argv){
        bool grouped=argv.Single()=="grouped";
        if(grouped){
            PySystem.InitializeClosedNativeCorePlan("authority-host.py",[]);
            PySystem.RegisterClosedNativePlanFunctools();
            PySystem.RegisterClosedNativePlanFuture();
            PySystem.RegisterClosedNativePlanWarnings();
            PySystem.RegisterClosedNativePlanOs();
            PySystem.FinishClosedNativeRegistrationPlan(3233);
        }else PySystem.InitializeCompiledBase("authority-host.py",[]);
        var registry=Registry();
        string[] nativeNames=registry.Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        Required(nativeNames.Length==(grouped?7:68),"native registry count");
        foreach(DictionaryEntry kv in registry){
            var row=kv.Value!;var t=row.GetType();Required((bool)t.GetProperty("NativeRegistration",Flags)!.GetValue(row)!&&
                (string)t.GetProperty("File",Flags)!.GetValue(row)! == "","omitted native file must be empty");
        }
        var sys=PyModules.Import("sys");var pyBuiltins=PyModules.Import("builtins");
        var a=typeof(PyModules).Assembly;
        var dict=(PyDict)a.GetType("RyuPy.Runtime.PyModuleBuiltins",throwOnError:true)!.GetField("Default",Flags)!.GetValue(null)!;
        var builtinKeys=dict.Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        Required(builtinKeys.Contains("__import__")&&builtinKeys.Contains("globals")&&builtinKeys.Contains("getattr")&&!builtinKeys.Contains("exec"),"actual builtin authority key inventory");
        Required(ReferenceEquals(sys.GetAttr("version_info"),PySystemVersion.VersionInfo),"exact version_info identity");
        var ver=sys.GetAttr("version_info");Required(ver is PyVersionInfo&&Equals(PyOps.GetItem(ver,0L),3L),"actual version value");
        Required(sys.GetAttr("modules") is PyModuleView,"actual module cache alias capability");
        var dangerous=pyBuiltins.GetAttr("__import__");
        Required(dict.TryGet("__import__",out object? expectedImport)&&ReferenceEquals(dangerous,expectedImport),"actual import capability identity");

        var os=PyModules.Import("os");var env=os.GetAttr("environ");
        Required(env is PyEnvironment,"actual environment receiver");
        Required(Equals(Method(env,"get","RYUPY_AUTHORITY_OWN_TEST_KEY","fallback"),"own-value"),"actual owned environment plain value");
        Required(Equals(Method(env,"get","RYUPY_AUTHORITY_OWN_ABSENT_KEY","fallback"),"fallback"),"actual owned missing default");
        var future=PyModules.Import("__future__");var feature=future.GetAttr("division");var annotation=future.GetAttr("annotations");
        Required(feature!.GetType().FullName=="RyuPy.Runtime.PyFuture+Feature"&&annotation!.GetType()==feature.GetType(),"actual native immutable feature receiver");
        Required(Equals(Member(feature,"compiler_flag"),131072L)&&Equals(Member(annotation,"compiler_flag"),16777216L),"actual future data");
        var nativeLru=PyModules.Import("functools").GetAttr("lru_cache");
        var nativeWarn=PyModules.Import("warnings").GetAttr("warn");
        string lruMethod=Names(nativeLru,"PyFunctools"),warnMethod=Names(nativeWarn,"PyWarnings");
        var decorator=Call(nativeLru,1000L,false);
        int calls=0;
        var callback=PyNativeFunctions.Create("owned_callback",["x"],[null],1,values=>{calls++;return (long)values[0]!+1;});
        // Existing function-host contract supplies real lexical qualname, as compiled source does.
        PyObject.SetAttr(callback,"__qualname__","owned_callback");
        var wrapper=Call(decorator,callback);
        Required(wrapper is PyLruCache&&ReferenceEquals(typeof(PyLruCache).GetField("_function",Flags)!.GetValue(wrapper),callback),"actual private callback, no public wrapper substitution");
        Required(Equals(Call(wrapper,40L),41L)&&Equals(Call(wrapper,40L),41L)&&calls==1,"actual callback cache semantics");
        var encoded=Method("plain","encode");Required(encoded is PyBytes&&Equals(PyOps.Len(encoded),5L),"actual default string encoding");
        var split=Method("a.b","split",".");Required(split is PyList&&Equals(PyOps.Len(split),2L),"actual split");
        var formatted=PyOps.CallValue(PyOps.PrepareMethod("x={value}","format"),[],["value"],[5L]);
        Required(Equals(formatted,"x=5"),"actual literal named format");
        var ownDict=new PyDict();ownDict.Set("x",7L);Required(Equals(Method(ownDict,"get","x"),7L),"actual dictionary get");
        // Native warning path reads source identity but no omitted native
        // registration can participate because native File is empty.
        PyModules.Register("authority_host","","authority-host.py",()=>{},name=>name=="__name__"?"authority_host":throw new PyAttributeError(name),(_,_,_)=>{});
        Required(PyModules.ModuleForFile("authority-host.py")=="authority_host","actual warning source registration mapping");
        long depth=PyTraceback.PushFrame("authority-host.py","probe");PyTraceback.SetLine(1);
        try{Required(Call(nativeWarn,"authority-owned-warning") is PyNone,"warning plain None result");}
        finally{PyTraceback.PopTo(depth);}
        // Unchanged registry identity through ordinary calls. Distinct real
        // dynamic import control demonstrates why source authority must reject.
        Required(registry.Count==nativeNames.Length+1,"ordinary native contracts changed registry");
        bool failed=false;try{var m=Call(dangerous,"math");Required(!grouped&&ReferenceEquals(m,PyModules.Import("math")),"actual default dynamic import result");}
        catch(PyModuleNotFoundError){failed=true;}
        Required(failed==grouped,"actual dynamic import is not a plain capability");
        Console.WriteLine(JsonSerializer.Serialize(new{mode=argv.Single(),runtime_sha=Convert.ToHexString(SHA256.HashData(System.IO.File.ReadAllBytes(a.Location))).ToLowerInvariant(),native_names=nativeNames,builtin_keys=builtinKeys,lru_delegate=lruMethod,warn_delegate=warnMethod,env_type=env!.GetType().FullName,version_type=ver!.GetType().FullName,future_type=feature.GetType().FullName,warning_source_identity=true,all_native_files_empty=true,omitted_dynamic_import_fails=failed,source_authority_proven=false}));
    }
}
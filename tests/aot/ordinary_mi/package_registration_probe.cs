// NativeAOT 小宿主只核 Python 层不可替换的真实登记：同名同路径重登记不应认证旧缓存。
// 它不是编译器 OneFile 成功证据；真实应用与本收据分开运行。
using System;
using System.Collections.Generic;
using RyuPy.Runtime;
if (System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported)
    throw new Exception("requires actual NativeAOT");
const string name = "recorded";
var marker = new object();
var slots = new Dictionary<string,object?>();
int initializations=0, memberReads=0;
void Register() => PyModules.RegisterSourceLocated(name,name,"__init__.py",2,
    "_internal/resources/v1/modules/recorded/__init__.py",true,true,
    () => {
        initializations++;
        foreach(string key in new[]{"__spec__","__loader__","__cached__","__path__"})
            slots[key]=PyModules.ModuleMetadata(name,key);
        slots["Value"]=marker;
    },
    key=>{
        if (key=="Value") memberReads++;
        return slots.TryGetValue(key,out object? value) ? value : throw new PyAttributeError("missing");
    },
    (_,key,value)=>slots[key]=value);
void Require(bool predicate){if(!predicate) throw new Exception("incorrect package generation");}
Register();
var first=PyModules.Import(name);
Require(ReferenceEquals(PyModules.ReadLinkedPackageMember(name,"Value"),marker) && initializations==1 && memberReads==1);
Register();
Require(ReferenceEquals(PyModules.Import(name),first));
try { _=PyModules.ReadLinkedPackageMember(name,"Value"); }
catch(PyNotImplementedError e) {
    Require(e.Message.Contains("unchanged completed native package") && initializations==1 && memberReads==1);
    Console.WriteLine("same cached object refused after same-name same-path re-registration; no member read");
    return;
}
throw new Exception("wrong registration accepted");

// 真实索引目录的 token 是有意义的虚拟搜索位置，而不是假造的 CPython stdlib 文件路径。
// 只有明确登记为包的原始字典及明确登记的直接子项才可在此域解析；不从名称中的点推断类别。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    private sealed record RegistryPackage(string Name, Registration Registration,OriginalDictionary Original)
    {
        internal PyModule? Issued;internal PyList? Path;internal PyInstance? Spec;internal RegistryLoader? Loader;
        internal readonly Dictionary<string,Registration> Members=new(StringComparer.Ordinal);
        internal string Token=>"ryupy-native://registry/"+Name;
    }
    private sealed record RegistryChild(string Name,string Key,RegistryPackage Parent,Registration Code);
    private static readonly ConditionalWeakTable<Registration,RegistryPackage> RegistryPackages=new();
    private static readonly ConditionalWeakTable<Registration,RegistryChild> RegistryChildren=new();
    private sealed class RegistryLoader(string name):PyNativeObject
    {
        public override string TypeName=>"RyuPyNativeRegistryLoader";
        public override object? GetAttr(string key)=>key switch{
            "get_source"=>PyNativeFunctions.Create("get_source",["fullname"],[null],1,a=>a[0] is string n && n==name?PyNone.Instance:throw new PyImportError("not this registry module")),
            "is_package"=>PyNativeFunctions.Create("is_package",["fullname"],[null],1,a=>a[0] is string n && n==name?true:throw new PyImportError("not this registry module")),
            _=>throw Missing(key)};
    }
    private static PyNotImplementedError CatalogReject(string why)=>new("native registry: "+why);
    private static bool Simple(string name){
        if(string.IsNullOrEmpty(name)||char.IsAsciiDigit(name[0])||name.StartsWith("__",StringComparison.Ordinal))return false;
        foreach(char c in name)if(!char.IsAsciiLetterOrDigit(c)&&c!='_')return false;
        return true;
    }
    private static bool Competes(string name)=>CandidateCode.ContainsKey(name)||CandidateLocations.ContainsKey(name)
        ||CandidateRoots.Contains(name)||ActiveUnavailable.ContainsKey(name)||OutsideSources.Contains(name);
    internal static void RegisterExactCatalogPackage(string name,Dictionary<string,object?> attributes)
    {
        if(!Simple(name))throw CatalogReject("root must not use a child spelling");
        RegisterCatalogPackageCore(name,attributes);
    }
    private static void RegisterCatalogPackageCore(string name,Dictionary<string,object?> attributes)
    {
        if(Registry.ContainsKey(name)||Cache.ContainsKey(name)||Competes(name)||PyProvider.Current is not null
            || attributes.ContainsKey("__path__")||attributes.ContainsKey("__spec__")||attributes.ContainsKey("__loader__")||attributes.ContainsKey("__getattr__"))
            throw CatalogReject("package has conflicting declarations");
        RegisterNativeDictionary(name,attributes,static()=>{},null,true,name);
        var registration=Registry[name];
        if(!OriginalDictionaries.TryGetValue(registration,out var original))throw CatalogReject("nonordinary package dictionary");
        RegistryPackages.Add(registration,new(name,registration,original));
    }
    internal static void RegisterExactCatalogChild(string owner,string key,Dictionary<string,object?> attributes,PyModuleInit? init=null,Action<string,object?>? beforeSet=null)
    {
        string name=owner+"."+key;
        if(!Simple(key)||PyProvider.Current is not null||Competes(name)||Cache.ContainsKey(name)||Registry.ContainsKey(name)
            || !Registry.TryGetValue(owner,out var r)|| !RegistryPackages.TryGetValue(r,out var package)||package.Issued is not null
            || attributes.ContainsKey("__path__")||attributes.ContainsKey("__getattr__"))throw CatalogReject("unproven child declaration");
        RegisterBootstrapDictionary(name,attributes,beforeSet,initialize:init);
        var reg=Registry[name];if(!OriginalDictionaries.TryGetValue(reg,out _))throw CatalogReject("nonordinary child dictionary");
        package.Members.Add(key,reg);RegistryChildren.Add(reg,new(name,key,package,reg));
    }
    private static void PrepareRegistryPackage(RegistryPackage p,PyModule m)
    {
        if(p.Issued is not null||PyProvider.Current is not null||!PyModuleSpec.CanBuildRegistrySpec())throw CatalogReject("changed or retired package");
        var loader=new RegistryLoader(p.Name);
        // 不把虚拟 token 标成源文件或磁盘位置；同一个可变 Python list 同时属于包和真实 spec。
        var spec=PyModuleSpec.New(p.Name,loader,p.Token,true);
        var path=(PyList)PyModuleSpec.Get(spec,"submodule_search_locations")!;path.Append(p.Token);
        var d=p.Original.Store;d["__path__"]=path;d["__spec__"]=spec;d["__loader__"]=loader;
        m.RegistryPackageMetadata=true;p.Issued=m;p.Path=path;p.Loader=loader;p.Spec=spec;
    }
    private static PyModule RequireIndexedParent(RegistryPackage p,PyModule? actual)
    {
        if(PyProvider.Current is not null||Competes(p.Name)||!Registry.TryGetValue(p.Name,out var r)||!ReferenceEquals(r,p.Registration)
            || !Cache.TryGetValue(p.Name,out var m)||m.State!=2||m.ForeignObject is not null||m.DynamicAttributes.Count!=0
            || !ReferenceEquals(actual,m)||!ReferenceEquals(p.Issued,m)||!CompletedDictionaries.TryGetValue(m,out var done)||!ReferenceEquals(done,r)
            || p.Spec is null||!PyModuleSpec.IsOriginal(p.Spec))throw CatalogReject("unproven package cache");
        var d=p.Original.Store;
        if(d.ContainsKey("__getattr__")||!d.TryGetValue("__spec__",out var spec)||!ReferenceEquals(spec,p.Spec)
            ||!d.TryGetValue("__loader__",out var loader)||!ReferenceEquals(loader,p.Loader)
            ||!d.TryGetValue("__path__",out var path)||!ReferenceEquals(path,p.Path)
            ||!ReferenceEquals(PyModuleSpec.Get(p.Spec,"submodule_search_locations"),p.Path)
            ||!ReferenceEquals(PyModuleSpec.Get(p.Spec,"loader"),p.Loader)||PyModuleSpec.Get(p.Spec,"name") is not string n||n!=p.Name
            ||PyModuleSpec.Get(p.Spec,"origin") is not string origin||origin!=p.Token)throw CatalogReject("changed native package path or spec");
        return m;
    }
    private static void RequireIndexedChild(RegistryChild child,PyModule? parent)
    {
        var p=child.Parent;_=RequireIndexedParent(p,parent);RejectImportFinderHooks();
        if(p.Path is not {Count:1} || p.Path.GetItem(0L) is not string token || token!=p.Token || !p.Members.TryGetValue(child.Key,out var registration)
            ||!ReferenceEquals(registration,child.Code)||!Registry.TryGetValue(child.Name,out var current)||!ReferenceEquals(current,registration)
            ||Competes(child.Name))throw CatalogReject("unproven native child search");
    }
}
#endif

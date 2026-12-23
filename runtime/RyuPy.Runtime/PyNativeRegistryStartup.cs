// 显式编译产物的冷启动请求不是权限。平台注册器仍须实际签发包目录、子项、别名，且不得抢占源文件。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyNativeModules
{
#if RYUPY_NATIVE_ORIGIN
    private static HashSet<string>? requests,packages,occupied;
    internal static bool RegistryTreePrepared {get;private set;}
    internal static bool RegistryPrepared=>requests is not null;
    internal static bool HasRegistryRequest(string name)=>requests?.Contains(name)==true;
    internal static bool WantsRegistryPackage(string name)=>packages?.Contains(name)==true;
    internal static bool HasCompetingRoot(string name)=>occupied?.Contains(name)==true;
    private static bool Valid(string s)=>s.Length>0 && !char.IsAsciiDigit(s[0]) && Array.TrueForAll(s.ToCharArray(),c=>char.IsAsciiLetterOrDigit(c)||c=='_');
    /// <summary>在原基础启动之前接收闭图中实际请求及项目搜索根已有候选，仅限新的独立进程。</summary>
    public static void PrepareRegistryOrigins(string names,string roots)=>PrepareRegistry(names,roots,false);
    /// <summary>仅收集所请求名称的显式前缀；登记每一层的资格仍来自注册器，不来自名称。</summary>
    public static void PrepareRegistryTree(string names,string roots)=>PrepareRegistry(names,roots,true);
    private static void PrepareRegistry(string names,string roots,bool tree)
    {
        if(PyProvider.Current is not null||_registered||requests is not null||names.Length>65536||roots.Length>73728)
            throw new PyNotImplementedError("native registry: nonfresh startup");
        var found=new HashSet<string>(StringComparer.Ordinal);var parents=new HashSet<string>(StringComparer.Ordinal);
        var disk=new HashSet<string>(StringComparer.Ordinal);
        if(roots.Length!=0)foreach(string n in roots.Split(','))if(!Valid(n)||!disk.Add(n)||disk.Count>8192)throw new PyNotImplementedError("native registry: ambiguous root inventory");
        foreach(string n in names.Split(',')){
            var parts=n.Split('.');
            if((tree?parts.Length is <2 or >64:parts.Length!=2)||Array.Exists(parts,x=>!Valid(x)||x.StartsWith("__",StringComparison.Ordinal))||disk.Contains(parts[0])||!found.Add(n)||found.Count>1024)
                throw new PyNotImplementedError("native registry: invalid or competing source");
            string segment=parts[0];parents.Add(segment);
            for(int i=1;i+1<parts.Length;i++){segment+="."+parts[i];parents.Add(segment);}
            if(parents.Count>8192)throw new PyNotImplementedError("native registry: ancestry budget exceeded");
        }
        requests=found;packages=parents;occupied=disk;RegistryTreePrepared=tree;
    }
#endif
}

public static partial class PyModules
{
    // 显式角色声明来自原有标准库平台注册器。未选择的构建/入口仍登记原来的字典，不分配元数据或目录。
    internal static void RegisterDeclaredPackage(string name,Dictionary<string,object?> values)
    {
#if RYUPY_NATIVE_ORIGIN
        if(PyNativeModules.WantsRegistryPackage(name)){
            int dot=name.LastIndexOf('.');
            if(dot<0)RegisterExactCatalogPackage(name,values);
            else if(PyNativeModules.RegistryTreePrepared)RegisterCatalogSubpackage(name[..dot],name[(dot+1)..],values);
            else throw CatalogReject("nested native package requires verified ancestry");
            return;
        }
#endif
        RegisterBootstrapDictionary(name,values);
    }
    internal static void RegisterDeclaredChild(string name,Dictionary<string,object?> values)=>RegisterDeclaredChild(name,values,null);
    internal static void RegisterDeclaredChild(string name,Dictionary<string,object?> values,Action<string,object?>? beforeSet)
    {
#if RYUPY_NATIVE_ORIGIN
        int dot=name.LastIndexOf('.');
        if(dot>0 && PyNativeModules.WantsRegistryPackage(name[..dot])){
            RegisterExactCatalogChild(name[..dot],name[(dot+1)..],values,beforeSet:beforeSet);return;
        }
#endif
        RegisterBootstrapDictionary(name,values,beforeSet);
    }
#if RYUPY_NATIVE_ORIGIN
    internal static bool PublishDeclaredAliasIfRequested(string owner,string key,string canonical,Dictionary<string,object?> values)
    {
        if(!PyNativeModules.HasRegistryRequest(owner+"."+key))return false;
        if(PyNativeModules.HasCompetingRoot(canonical)||Competes(canonical)||Registry.ContainsKey(canonical)||Cache.ContainsKey(canonical))
            throw CatalogReject("canonical alias source competes with project or existing module");
        RegisterBootstrapDictionary(canonical,values);PublishExactCatalogAlias(owner,key,canonical);
        return true;
    }
#endif
}

// 每个间接父节点都须同时是上一级目录的已登记成员和自己的真实包注册。
// 没有搜索根、目录角色、完成实例和父挂接的点分名字不构成路径。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    // 新追加的平台注册声明只在树模式生效；旧入口保持原 bootstrap 字典和钩子。
    internal static void RegisterTreePackage(string name,Dictionary<string,object?> values){
#if RYUPY_NATIVE_ORIGIN
        if(PyNativeModules.RegistryTreePrepared){RegisterDeclaredPackage(name,values);return;}
#endif
        RegisterBootstrapDictionary(name,values);
    }
    internal static void RegisterTreeLeaf(string name,Dictionary<string,object?> values,Action<string,object?>? beforeSet=null){
#if RYUPY_NATIVE_ORIGIN
        if(PyNativeModules.RegistryTreePrepared){RegisterDeclaredChild(name,values,beforeSet);return;}
#endif
        RegisterBootstrapDictionary(name,values,beforeSet);
    }
#if RYUPY_NATIVE_ORIGIN
    internal static void RegisterCatalogSubpackage(string owner,string key,Dictionary<string,object?> attributes){
        string name=owner+"."+key;
        if(!Simple(key) || !Registry.TryGetValue(owner,out var r) || !RegistryPackages.TryGetValue(r,out var parent) ||
            parent.Name!=owner || parent.Issued is not null || parent.Members.ContainsKey(key))throw CatalogReject("missing real package ancestor");
        RegisterCatalogPackageCore(name,attributes);
        var code=Registry[name];
        parent.Members.Add(key,code);
        RegistryChildren.Add(code,new(name,key,parent,code));
    }
    // 快照是注册对象而不是名字路径；对缓存的读在导入现场再沿整条链核验。
    internal static INativeNames BindRegistryTreeNames(string name,string[] keys){
        if(RegistryAliases.ContainsKey(name))return BindCatalogNames(name,keys);
        if(!Registry.TryGetValue(name,out var leaf) || RegistryPackages.TryGetValue(leaf,out _) ||
           !RegistryChildren.TryGetValue(leaf,out var edge))throw CatalogReject("not a registered native tree leaf");
        var edges=new List<RegistryChild>();var seen=new HashSet<Registration>();var reg=leaf;
        while(true){
            var parent=edge.Parent;
            if(edges.Count>=63 || !seen.Add(reg) || !ReferenceEquals(edge.Code,reg) ||
              edge.Name!=parent.Name+"."+edge.Key || Competes(edge.Name) || Competes(parent.Name) ||
              !Registry.TryGetValue(edge.Name,out var current) || !ReferenceEquals(current,reg) ||
              !parent.Members.TryGetValue(edge.Key,out var indexed) || !ReferenceEquals(indexed,reg) ||
              !Registry.TryGetValue(parent.Name,out reg!) || !ReferenceEquals(parent.Registration,reg) ||
              !RegistryPackages.TryGetValue(reg,out var pkg) || !ReferenceEquals(parent,pkg))
                throw CatalogReject("disconnected native member registration");
            edges.Add(edge);
            if(!RegistryChildren.TryGetValue(reg,out edge!)){
                if(!Simple(parent.Name))throw CatalogReject("unproven native path root");
                edges.Reverse();
                return new TreeNames(parent,edges.ToArray(),NativeDictionaryNames.BindVerified(name,keys,true,true));
            }
        }
    }
    private sealed class TreeNames(RegistryPackage root,RegistryChild[] edges,NativeDictionaryNames names):INativeNames
    {
        private static PyModule Attached(RegistryChild edge,PyModule parent){
            RequireIndexedChild(edge,parent);
            if(!Cache.TryGetValue(edge.Name,out var child) || child.State!=2 || child.ForeignObject is not null || child.DynamicAttributes.Count!=0 ||
              !CompletedDictionaries.TryGetValue(child,out var code) || !ReferenceEquals(code,edge.Code) ||
              !edge.Parent.Original.Store.TryGetValue(edge.Key,out var exposed) || !ReferenceEquals(exposed,child))
                throw CatalogReject("changed native cache or public child attachment");
            return child;
        }
        private PyModule CheckPrefix(PyModule first,int end){
            var p=RequireIndexedParent(root,first);
            for(int i=0;i<end;i++)p=Attached(edges[i],p);
            return p;
        }
        private PyModule Visit(bool load){
            var first=load?OriginalRoot(root.Name,root.Registration):Cache.TryGetValue(root.Name,out var r)?r:throw CatalogReject("lost registered native root");
            var p=RequireIndexedParent(root,first);
            for(int i=0;i<edges.Length;i++){
                var e=edges[i];
                if(!Cache.TryGetValue(e.Name,out var m)){
                    RequireIndexedChild(e,p);
                    if(!load || e.Parent.Original.Store.ContainsKey(e.Key))throw CatalogReject("unproven cold native tree member");
                    m=InitializeRegisteredModule(e.Name,p,e.Key,e.Code);
                    // 初始化器可产生副作用；执行更深一层前重验已经经历的整条祖先路径。
                    if(!ReferenceEquals(p,CheckPrefix(first,i)))throw CatalogReject("native ancestor changed while loading");
                }
                p=Attached(e,p);if(!ReferenceEquals(p,m))throw CatalogReject("replaced native tree member");
            }
            return p;
        }
        public PyModule Import()=>Visit(true);
        public object? Read(PyModule module,string key){
            if(!ReferenceEquals(module,Visit(false)))throw CatalogReject("changed final native leaf");
            return names.Read(module,key);
        }
    }
#endif
}

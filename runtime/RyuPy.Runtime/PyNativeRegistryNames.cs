// 真实子模块必须经过原父目录，别名则必须早已通过同一 canonical 模块和所有者发布。两种路径不可互换。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    private sealed record RegistryAlias(string Alias,string Key,string Owner,Registration Parent,PyModule Publisher,
        string Canonical,Registration Code,PyModule Target);
    private static readonly Dictionary<string,RegistryAlias> RegistryAliases=new(StringComparer.Ordinal);
    private static PyModule OriginalRoot(string name,Registration r)
    {
        if(PyProvider.Current is not null||Competes(name)||!Simple(name)||!Registry.TryGetValue(name,out var original)
            ||!ReferenceEquals(r,original)||!OriginalDictionaries.TryGetValue(r,out _))throw CatalogReject("changed canonical root");
        var m=Cache.TryGetValue(name,out var cached)?cached:InitializeRegisteredModule(name,null,null,r);
        if(!Cache.TryGetValue(name,out var final)||!ReferenceEquals(final,m)||m.State!=2||m.ForeignObject is not null||m.DynamicAttributes.Count!=0
            ||!CompletedDictionaries.TryGetValue(m,out var done)||!ReferenceEquals(done,r))throw CatalogReject("changed canonical cache");
        return m;
    }
    // 只允许原生 bootstrap 显式调用；不扩展 Python 的可写 sys.modules 别名接口。
    internal static void PublishExactCatalogAlias(string owner,string key,string canonical)
    {
        string alias=owner+"."+key;
        if(!Simple(owner)||!Simple(key)||!Simple(canonical)||owner==canonical||PyProvider.Current is not null||Competes(alias)
            ||Registry.ContainsKey(alias)||Cache.ContainsKey(alias)||RegistryAliases.ContainsKey(alias)
            ||!Registry.TryGetValue(owner,out var parent)||!Registry.TryGetValue(canonical,out var code)
            ||!OriginalDictionaries.TryGetValue(parent,out var od)||!OriginalDictionaries.TryGetValue(code,out var cd)
            ||RegistryPackages.TryGetValue(parent,out _)||od.Store.ContainsKey("__path__")||od.Store.ContainsKey("__getattr__")
            ||cd.Store.ContainsKey("__path__")||cd.Store.ContainsKey("__getattr__")||od.Store.ContainsKey(key))
            throw CatalogReject("conflicting alias publication");
        var publisher=OriginalRoot(owner,parent);var target=OriginalRoot(canonical,code);
        publisher.SetAttr(key,target);
        if(!od.Store.TryGetValue(key,out var v)||!ReferenceEquals(v,target)||Registry.ContainsKey(alias)||Cache.ContainsKey(alias)
            ||!Cache.TryGetValue(owner,out var c)||!ReferenceEquals(c,publisher)||!Cache.TryGetValue(canonical,out c)||!ReferenceEquals(c,target))
            throw CatalogReject("interrupted alias publication");
        Cache.Add(alias,target);RegistryAliases.Add(alias,new(alias,key,owner,parent,publisher,canonical,code,target));
    }
    private static PyModule CheckCatalogAlias(RegistryAlias a)
    {
        if(PyProvider.Current is not null||Competes(a.Alias)||Competes(a.Owner)||Competes(a.Canonical)||Registry.ContainsKey(a.Alias)
            ||!Registry.TryGetValue(a.Canonical,out var r)||!ReferenceEquals(r,a.Code)||!Registry.TryGetValue(a.Owner,out r)||!ReferenceEquals(r,a.Parent)
            ||!Cache.TryGetValue(a.Alias,out var m)||!ReferenceEquals(m,a.Target)||!Cache.TryGetValue(a.Canonical,out m)||!ReferenceEquals(m,a.Target)
            ||!Cache.TryGetValue(a.Owner,out var p)||!ReferenceEquals(p,a.Publisher)||!CompletedDictionaries.TryGetValue(p,out var done)||!ReferenceEquals(done,a.Parent)
            ||!CompletedDictionaries.TryGetValue(m,out done)||!ReferenceEquals(done,a.Code)||p.State!=2||m.State!=2
            ||!OriginalDictionaries.TryGetValue(a.Parent,out var source)||source.Store.ContainsKey("__path__")||source.Store.ContainsKey("__getattr__")
            ||p.DynamicAttributes.Count!=0||p.ForeignObject is not null||!source.Store.TryGetValue(a.Key,out var v)||!ReferenceEquals(v,m))
            throw CatalogReject("changed published alias or parent");
        return m;
    }
    internal static INativeNames BindCatalogNames(string name,string[] keys)
    {
        if(RegistryAliases.TryGetValue(name,out var alias)){
            _=CheckCatalogAlias(alias);
            return new CatalogNames(null,alias,NativeDictionaryNames.Bind(alias.Canonical,keys));
        }
        if(!Registry.TryGetValue(name,out var reg)||!RegistryChildren.TryGetValue(reg,out var child)||child.Name!=name||Competes(child.Parent.Name))
            throw CatalogReject("not a declared package member or alias");
        return new CatalogNames(child,null,NativeDictionaryNames.BindCore(name,keys,true));
    }
    private sealed class CatalogNames(RegistryChild? child,RegistryAlias? alias,NativeDictionaryNames grant): INativeNames
    {
        private PyModule Member(RegistryChild c,bool load)
        {
            var p=c.Parent;
            PyModule parent;
            if(load)parent=OriginalRoot(p.Name,p.Registration);
            else if(!Cache.TryGetValue(p.Name,out var owner))throw CatalogReject("lost completed parent");
            else parent=owner;
            RequireIndexedChild(c,parent);
            PyModule module;
            if(Cache.TryGetValue(c.Name,out var cached))module=cached;
            else{
                if(!load||p.Original.Store.ContainsKey(c.Key))throw CatalogReject("shadowed cold member");
                module=InitializeRegisteredModule(c.Name,parent,c.Key,c.Code);
            }
            RequireIndexedChild(c,parent);
            if(!Cache.TryGetValue(c.Name,out var actual)||!ReferenceEquals(actual,module)||!CompletedDictionaries.TryGetValue(actual,out var issuer)
                ||!ReferenceEquals(issuer,c.Code)||!p.Original.Store.TryGetValue(c.Key,out var attachment)||!ReferenceEquals(attachment,actual))
                throw CatalogReject("changed child cache or parent attachment");
            return module;
        }
        public PyModule Import()=>child is {} c?Member(c,true):CheckCatalogAlias(alias!);
        public object? Read(PyModule module,string key)
        {
            var m=child is {} c?Member(c,false):CheckCatalogAlias(alias!);
            if(!ReferenceEquals(module,m))throw CatalogReject("replaced native name source");
            return grant.Read(m,key);
        }
    }
}
#endif

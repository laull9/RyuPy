// 活跃包只依赖已认证的每个直接硬源。复用普通两阶段 fromlist，图不会自行模拟 getter 或提前 store。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    // 来自当前 sys.modules 的原生模块至少有已验证的一次强持有；替换一个别名不会释放最后引用。
    private static bool IsPinnedQualifiedMember(object? value){
        if(value is not PyModule m || !PyModules.TryCached(m.Name,out var current) || !ReferenceEquals(m,current)
            || !States.TryGetValue(m,out var state) || state.Code is not {} code || !Origins.TryGetValue(code,out var child))return false;
        _=OriginValues(child,m);return true;
    }
    private static object? ReadQualifiedPublication(OriginFrame parent,PyDict values,string key){
        if(!parent.Writes.TryGetValue(key,out var pub) || !values.TryGet(key,out var value))
            throw RefuseStar("unpublished or stale active qualified parent binding");
        return CheckQualifiedPublication(pub,value);
    }
    private static object? CheckQualifiedPublication(OriginPublication pub,object? value){
        var p=pub.Proof;
        if(!p.Same(value))throw RefuseStar("stale qualified publication value");
        if(pub.Native is {} authority){
            if(pub.Instance is null || !pub.Instance.TryGetTarget(out var donor) || !ReferenceEquals(authority.Read(donor,p.Key!),value))
                throw RefuseStar("changed native publication origin");
            return value;
        }
        if(p.Issuer is not {} issuer || p.Source is null || !p.Source.TryGetTarget(out var old) ||
          !Origins.TryGetValue(issuer,out var issued) || !PyModules.TryCached(issuer.Name,out var origin) ||
          !ReferenceEquals(old,OriginValues(issued,origin,p.Key is null && issued.ModuleValues)) ||
          (p.Key is null ? !ReferenceEquals(origin,value) : !old.TryGet(p.Key,out var live) || !ReferenceEquals(live,value)))
            throw RefuseStar("unpublished or stale active qualified parent binding");
        return value;
    }
    private static void ImportQualifiedFromPackage(OriginFrame frame,OriginNode node,PyDict dest,MixedStep step,OriginNode?[] children,bool resolvedPackage,Action<string,object?,OriginPublication> write)
    {
        string name=node.Code.Name;
        var source=frame;
        while(source is not null && !ReferenceEquals(source.Node,node))source=source.Outer;
        bool completed=source is null;
        if(children.Length!=step.Names.Length || !node.Code.IsPackage || (!resolvedPackage && (!step.Parent || completed)))throw RefuseStar("changed fromlist source");
        PyModule parent;
        if(completed)parent=OriginLoad(node);
        else{
            var ancestor=frame.Node;
            while(ancestor is not null && !ReferenceEquals(ancestor,node))ancestor=ancestor.Parent;
            if(ancestor is null || source is not {Busy:true,Poison:false} || !PyModules.TryCached(name,out parent!))throw RefuseStar("changed active fromlist owner");
        }
        var values=OriginValues(node,parent,!completed);
        if(source is not null && !ReferenceEquals(StarGlobals(node.Code,source.Context.State),values))throw RefuseStar("unrelated live parent");
        var members=new Dictionary<string,OriginNode>(StringComparer.Ordinal);
        for(int i=0;i<children.Length;i++)if(children[i] is {} c){
            if(!ReferenceEquals(c.Parent,node) || c.Code.Name!=name+"."+step.Names[i].Key)throw RefuseStar("wrong active fromlist child");
            members[c.Code.Name]=c;
        }
        var receipt=PyModules.PrepareOwnedFrozenFromList(parent,node.Code,Array.ConvertAll(step.Names,n=>(object?)n.Key),s=>{
            if(frame.Poison || source?.Poison==true || !members.TryGetValue(s,out var child))throw RefuseStar("unplanned self child discovery");
            _=OriginLoad(child);
        },completed);
        // IMPORT_FROM 必须逐次现场读。重试时已成功的子项可能只有 sys.modules，没有再次父挂接。
        for(int i=0;i<children.Length;i++){
            if(frame.Poison || source?.Poison==true || !ReferenceEquals(values,OriginValues(node,parent,!completed)) || !ReferenceEquals(dest,StarGlobals(frame.Node.Code,frame.Context.State)))throw RefuseStar("changed self import receiver");
            var (key,alias)=step.Names[i];var value=PyModules.ReadNativeFromList(receipt,key);var child=children[i];
            if(completed && values.TryGet(key,out var attr)){
                if(!ReferenceEquals(value,attr))throw RefuseStar("changed completed package member");
                if(!States.TryGetValue(parent,out var generation))throw RefuseStar("lost completed package generation");
                if(CompletedPublications.TryGetValue(generation,out var known) && known.TryGetValue(key,out var proof)){
                    _=CheckQualifiedPublication(proof,value);write(alias,value,proof);continue;
                }
                if(attr is PyModule seen){
                    if(child is null || !PyModules.TryCached(child.Code.Name,out var current) || !ReferenceEquals(seen,current))throw RefuseStar("unproven module-valued package attribute");
                    _=OriginValues(child,seen);
                }
                write(alias,value,new(new(value is null?null:new(value),node.Code,new(values),key)));continue;
            }
            if(source is not null && source.Writes.TryGetValue(key,out var existing) && values.TryGet(key,out _)){
                if(!ReferenceEquals(value,ReadQualifiedPublication(source,values,key)))throw RefuseStar("changed previously published self key");
                write(alias,value,existing);continue;
            }
            if(child is null || value is not PyModule m || !PyModules.TryCached(child.Code.Name,out var cached) || !ReferenceEquals(m,cached))throw RefuseStar("shadowed self fromlist member");
            var globals=OriginValues(child,m);write(alias,m,new(new(new(m),child.Code,new(globals),null)));
        }
    }
}
#endif

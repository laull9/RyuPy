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
        if(!parent.Writes.TryGetValue(key,out var pub) || !values.TryGet(key,out var value) || !pub.Proof.Same(value))
            throw RefuseStar("unpublished or stale active qualified parent binding");
        var p=pub.Proof;
        if(pub.Native is {} authority){
            if(pub.Instance is null || !pub.Instance.TryGetTarget(out var donor) || !ReferenceEquals(authority.Read(donor,p.Key!),value))
                throw RefuseStar("changed native publication origin");
            return value;
        }
        if(p.Issuer is not {} issuer || p.Source is null || !p.Source.TryGetTarget(out var old) ||
          !Origins.TryGetValue(issuer,out var issued) || !PyModules.TryCached(issuer.Name,out var origin) ||
          !ReferenceEquals(old,OriginValues(issued,origin)) ||
          (p.Key is null ? !ReferenceEquals(origin,value) : !old.TryGet(p.Key,out var live) || !ReferenceEquals(live,value)))
            throw RefuseStar("unpublished or stale active qualified parent binding");
        return value;
    }
    private static void ImportQualifiedSelf(OriginFrame frame,OriginNode node,PyDict dest,MixedStep step,OriginNode[] children,Action<string,object?,OriginPublication> write)
    {
        string name=node.Code.Name;
        if(!ReferenceEquals(frame.Node,node) || !step.Parent || children.Length!=step.Names.Length || !PyModules.TryCached(name,out var parent)
            || !ReferenceEquals(OriginValues(node,parent,true),dest))throw RefuseStar("changed self fromlist owner");
        var members=new Dictionary<string,OriginNode>(StringComparer.Ordinal);
        for(int i=0;i<children.Length;i++){
            var c=children[i];if(!ReferenceEquals(c.Parent,node) || c.Code.Name!=name+"."+step.Names[i].Key)throw RefuseStar("wrong self fromlist child");
            members[c.Code.Name]=c;
        }
        var receipt=PyModules.PrepareOwnedFrozenFromList(parent,node.Code,Array.ConvertAll(step.Names,n=>(object?)n.Key),s=>{
            if(frame.Poison || !members.TryGetValue(s,out var child))throw RefuseStar("unplanned self child discovery");
            _=OriginLoad(child);
        });
        // IMPORT_FROM 必须逐次现场读。重试时已成功的子项可能只有 sys.modules，没有再次父挂接。
        for(int i=0;i<children.Length;i++){
            if(frame.Poison || !ReferenceEquals(dest,OriginValues(node,parent,true)))throw RefuseStar("changed self import receiver");
            var (key,alias)=step.Names[i];var value=PyModules.ReadNativeFromList(receipt,key);var child=children[i];
            if(frame.Writes.TryGetValue(key,out var existing) && dest.TryGet(key,out _)){
                if(!ReferenceEquals(value,ReadQualifiedPublication(frame,dest,key)))throw RefuseStar("changed previously published self key");
                write(alias,value,existing);continue;
            }
            if(value is not PyModule m || !PyModules.TryCached(child.Code.Name,out var cached) || !ReferenceEquals(m,cached))throw RefuseStar("shadowed self fromlist member");
            var globals=OriginValues(child,m);write(alias,m,new(new(new(m),child.Code,new(globals),null)));
        }
    }
}
#endif

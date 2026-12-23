// IMPORT_NAME 选择规范缓存中的目标；绑定可以是根、末级模块，也可以是当前父名下已发布的别的值。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private static OriginPublication ObservedPackageMember(OriginNode owner,PyModule module,PyDict values,string key,object? value)
    {
        if(!ReferenceEquals(values,OriginValues(owner,module,true)) || !values.TryGet(key,out var current) || !ReferenceEquals(current,value))
            throw RefuseStar("ordinary import parent changed");
        for(var f=ActiveOrigin;f is not null;f=f.Outer)
            if(ReferenceEquals(f.Node,owner) && f.Writes.TryGetValue(key,out var live)){
                _=CheckQualifiedPublication(live,value);return live;
            }
        if(States.TryGetValue(module,out var state) && CompletedPublications.TryGetValue(state,out var written) && written.TryGetValue(key,out var earlier)){
            _=CheckQualifiedPublication(earlier,value);return earlier;
        }
        throw RefuseStar("ordinary import encountered an unproven parent attribute");
    }
    private static (object? Value,OriginPublication Proof) ReadQualifiedModuleObject(OriginFrame frame,OriginNode source,MixedStep step)
    {
        var path=new List<OriginNode>();
        for(OriginNode? n=source;n is not null;n=n.Parent){
            path.Add(n);
            if(!PyModules.TryCached(n.Code.Name,out var live) || live.State!=1)continue;
            var a=frame.Node;while(a is not null && !ReferenceEquals(a,n))a=a.Parent;
            if(a is null || !n.Code.IsPackage)throw RefuseStar("ordinary import crossed an active nonancestor");
            _=OriginValues(n,live,true);
        }
        path.Reverse();
        if(path[0].Lineage.Length!=0 || (step.RootObject && path.Count==1))throw RefuseStar("unsupported ordinary import root");
        // 只有目标自身已被确认为当前结构祖先时允许直接取活对象。子冷加载复用唯一导入事务。
        bool active=PyModules.TryCached(source.Code.Name,out var cached) && cached.State==1;
        var final=OriginLoad(source,active,true);
        if(!PyModules.TryCached(path[0].Code.Name,out var root))throw RefuseStar("lost ordinary import root");
        var dict=OriginValues(path[0],root,true);
        OriginPublication proof=new(new(new(root),path[0].Code,new(dict),null));
        if(step.RootObject || path.Count==1)return(root,proof);
        PyModule parent=root;
        for(int i=1;i<path.Count;i++){
            var up=path[i-1];var child=path[i];string key=child.Code.Name[(up.Code.Name.Length+1)..];
            dict=OriginValues(up,parent,true);
            if(!PyModules.TryCached(child.Code.Name,out var actual))throw RefuseStar("missing imported module cache");
            var namespaceOfChild=OriginValues(child,actual,true);
            if(i==path.Count-1 && !ReferenceEquals(actual,final))throw RefuseStar("ordinary import changed generation");
            var value=PyModules.ReadNativeFromList(parent,key);
            if(ReferenceEquals(value,actual))proof=new(new(new(actual),child.Code,new(namespaceOfChild),null));
            else{
                // 仅真实已发布的末端值能替代规范叶；不在未知对象上执行任意后续 getter。
                proof=ObservedPackageMember(up,parent,dict,key,value);
                if(i!=path.Count-1)throw RefuseStar("unproved intermediate ordinary import alias");
            }
            if(i==path.Count-1)return(value,proof);
            parent=actual;
        }
        throw RefuseStar("empty ordinary import path");
    }
}
#endif

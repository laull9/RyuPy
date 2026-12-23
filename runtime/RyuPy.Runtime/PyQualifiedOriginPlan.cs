// 冷计划不执行 Python 用户代码；有限站点、结构性父导入、暖缓存重查和已发布父键独立重算。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private static void ProveQualifiedCold(OriginNode root,int nodeCount)
    {
        var state=new Dictionary<OriginNode,int>();
        var starred=new HashSet<OriginNode>();
        var named=new Dictionary<OriginNode,HashSet<string>>();int edges=0;
        void Load(OriginNode node,int depth)
        {
            if(depth>64)throw RefuseStar("qualified path too deep");
            if(state.TryGetValue(node,out int phase)){
                if(phase!=2)throw RefuseStar("unproven qualified cycle");
                return;
            }
            if(node.Parent is {} up && !state.ContainsKey(up)){
                Load(up,depth+1);
                // 已由父包正文成功载入的孙节点不再播放第二次。
                if(state.GetValueOrDefault(node)==2)return;
            }
            state.Add(node,1);
            var publications=new HashSet<string>(StringComparer.Ordinal);named.Add(node,publications);
            foreach(var site in node.Sites){
                var step=site.Step;var source=site.Source;
                if(++edges>1024)throw RefuseStar("too many scheduled imports");
                if(step.ModuleObject){
                    if(!node.ModuleValues || source is null || site.Native is not null)throw RefuseStar("unqualified module object");
                    for(OriginNode? route=source;route is not null;route=route.Parent){
                        if(state.GetValueOrDefault(route)!=1)continue;
                        OriginNode? prior=node;while(prior is not null && !ReferenceEquals(prior,route))prior=prior.Parent;
                        if(prior is null || !route.Code.IsPackage)throw RefuseStar("module-object non-structural cycle");
                    }
                    if(state.GetValueOrDefault(source)!=1)Load(source,depth+1);
                }else if(step.Copies){
                    if(!node.ValueFlow || !ReferenceEquals(source,node) || site.Native is not null ||
                      !publications.Contains(step.Names[0].Key) && !starred.Contains(node))throw RefuseStar("earlier module value not proven");
                }else if(site.Native is not null){
                    if(source is not null || step.Star || step.Parent)throw RefuseStar("invalid native site");
                }else if(source is null)throw RefuseStar("missing source");
                else if(site.ActiveChildren is {} children){
                    if(!source.Code.IsPackage || children.Length!=step.Names.Length)throw RefuseStar("invalid package fromlist");
                    if(site.ResolvedPackage){
                        if(state.GetValueOrDefault(source)==1){
                            OriginNode? ancestor=node;while(ancestor is not null && !ReferenceEquals(ancestor,source))ancestor=ancestor.Parent;
                            if(ancestor is null)throw RefuseStar("ordinary package backedge");
                        }else Load(source,depth+1);
                    }else if(state.GetValueOrDefault(source)!=1 || !step.Parent)throw RefuseStar("fromlist requires current active source");
                    for(int i=0;i<children.Length;i++){
                        if(children[i] is {} child){
                            if(!ReferenceEquals(child.Parent,source))throw RefuseStar("foreign fromlist member");
                            Load(child,depth+1);
                        }else if(!(site.ResolvedPackage && state[source]==2) && !named[source].Contains(step.Names[i].Key) && !starred.Contains(source))throw RefuseStar("fromlist requires source or earlier publication");
                    }
                }else if(step.Parent){
                    if(state.GetValueOrDefault(source)!=1)throw RefuseStar("expected a currently initializing parent");
                    foreach(var (key,_) in step.Names)if(!named[source].Contains(key) && !starred.Contains(source))throw RefuseStar("unproven qualified parent publication");
                }else Load(source,depth+1);
                if(step.Star)starred.Add(node);else foreach(var (_,alias) in step.Names)publications.Add(alias);
            }
            state[node]=2;
        }
        Load(root,0);
        if(state.Count!=nodeCount || edges==0)throw RefuseStar("unreachable qualified source or no import sites");
    }
}
#endif

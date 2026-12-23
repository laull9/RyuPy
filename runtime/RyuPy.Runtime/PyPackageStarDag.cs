// 多接收方计划按真实代码对象和每次初始化分别登记；真正的父包与写入字典不得混用。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private sealed record DagNode(PyCompiledModuleCode Code,PyCompiledModuleCode[] Sources,MixedStep[]? Steps,HashSet<string>? Watched);
    private static ConditionalWeakTable<PyCompiledModuleCode,Dictionary<string,DagNode>>? StarDags;
    private sealed record DagActive(PyModuleExecutionContext Context,int Thread,StarChainCursor Cursor,DagActive? Outer,HashSet<string>? Watched)
    {
        internal Dictionary<string,MixedPublication>? Published;
    }
    private static ConditionalWeakTable<PyModuleInstanceState,DagActive>? DagCursors;
    // 代码、状态与成功结束的方案三者均不可从公共 sys.modules 或模块属性伪造。
    private static ConditionalWeakTable<PyModuleInstanceState,DagNode>? MixedCompleted;
    private static void CheckMixedCompletion(PyModule loaded,DagNode node)
    {
        if(!States.TryGetValue(loaded,out var st) || MixedCompleted is null || !MixedCompleted.TryGetValue(st,out var receipt) || !ReferenceEquals(receipt,node))
            throw RefuseStar("cached source has no completed mixed transaction");
    }
    [ThreadStatic] private static DagActive? CurrentDag;
    internal static void CheckUnplannedDagImport()
    {
        if(StarDags is not null && CurrentDag is { } active){active.Cursor.Failed=true;throw RefuseStar("unplanned import inside DAG initialization");}
    }
    private static bool StartDag(PyCompiledModuleCode code,PyModuleExecutionContext context,bool registered)
    {
        if(StarDags is null || !PyModules.TryStarDagRoot(code.Package,out var root) ||
            !StarDags.TryGetValue(root!,out var nodes) || !nodes.TryGetValue(code.Name,out var node))return false;
        if(!registered || !ReferenceEquals(code,node.Code) || !ReferenceEquals(context.Builtins,PyModuleBuiltins.Default) || PyProvider.Current is not null)
            throw RefuseStar("DAG requires its actual registered native initialization");
        if(node.Steps is not null && !code.IsPackage)
        {
            var caller=CurrentDag;
            if(caller is null || !caller.Cursor.Busy || caller.Cursor.Failed ||
                caller.Context.State.Code is not {} issuer || !nodes.TryGetValue(issuer.Name,out var origin) || !ReferenceEquals(origin.Code,issuer) ||
                (uint)caller.Cursor.Next>=(uint)origin.Sources.Length || !ReferenceEquals(origin.Sources[caller.Cursor.Next],code))
                throw RefuseStar("cold mixed source outside its proven caller transaction");
        }
        _=StarGlobals(code,context.State);
        var cursor=new StarChainCursor();
        DagCursors??=new();
        var active=new DagActive(context,Environment.CurrentManagedThreadId,cursor,CurrentDag,node.Watched);
        if(!DagCursors.TryAdd(context.State,active))throw RefuseStar("DAG receiver reentered");
        var outer=CurrentDag;
        CurrentDag=active;
        try
        {
            code.Execute(context);
            if(cursor.Failed || cursor.Busy || cursor.Next!=node.Sources.Length)throw RefuseStar("incomplete DAG initializer");
            _=StarGlobals(code,context.State);
            if(node.Steps is not null)
            {
                MixedCompleted??=new();
                if(!MixedCompleted.TryAdd(context.State,node))throw RefuseStar("duplicate mixed module completion");
            }
        }
        finally{CurrentDag=outer;DagCursors.Remove(context.State);}
        return true;
    }
    private static bool HasStarDag(PyCompiledModuleCode root)=>StarDags?.TryGetValue(root,out _)==true;

    /// <summary>用编译器冻结的「接收方|来源,来源;…」验证整个有向无环图；任何失败都不留下局部授权。</summary>
    public static void BindPackageStarDag(string root,string tape)=>BindDag(root,tape,false);
    /// <summary>混合图把每个原始命名和别名绑定到同一有序站点；活动父读不是模块加载边。</summary>
    public static void BindPackageMixedDag(string root,string tape)=>BindDag(root,tape,true);
    private static void BindDag(string root,string tape,bool mixed)
    {
        if(PyProvider.Current is not null || string.IsNullOrEmpty(root) || root=="__main__" ||
            root.IndexOfAny(['.',',',';','|'])>=0 || tape.Length>1048576 || PyModules.TryCached(root,out _))
            throw RefuseStar("expected cold native DAG");
        var key=PyModules.StarCode(root,root,true);
        if(HasStarDag(key) || StarGraphs?.TryGetValue(key,out _)==true || StarChains?.TryGetValue(key,out _)==true ||
            packageStarPairs?.TryGetValue(key,out _)==true || orderedPlans?.TryGetValue(key,out _)==true)
            throw RefuseStar("conflicting package DAG");
        bool IsChild(string n)=>n.StartsWith(root+".",StringComparison.Ordinal) && n.Length>root.Length+1 &&
            n.AsSpan(root.Length+1).IndexOfAny(".,;|")<0 && n[(root.Length+1)..]!="__init__";
        var raw=new Dictionary<string,string[]>(StringComparer.Ordinal);
        var nodes=new Dictionary<string,DagNode>(StringComparer.Ordinal);
        var watched=mixed?new HashSet<string>(StringComparer.Ordinal):null;
        bool hasStar=false,hasNames=false;
        int edges=0;
        foreach(string item in tape.Split(';'))
        {
            int k=item.IndexOf('|');
            if(k<=0 || item.LastIndexOf('|')!=k || raw.Count>1024)throw RefuseStar("invalid DAG row");
            string name=item[..k];
            if(name!=root && !IsChild(name) || PyModules.TryCached(name,out _))throw RefuseStar("wrong DAG member");
            string[] names=k==item.Length-1?[]:item[(k+1)..].Split(',');
            edges+=names.Length;
            if(edges>1024 || !raw.TryAdd(name,names))throw RefuseStar("duplicate or large DAG");
            var steps=mixed?new MixedStep[names.Length]:null;
            if(steps is not null)for(int j=0;j<names.Length;j++)
            {
                string from=names[j];int split=from.IndexOf('!');
                if(split<=0 || split!=from.LastIndexOf('!'))throw RefuseStar("malformed mixed site");
                string target=from[..split];
                var step=MixedStep.Decode(from[(split+1)..]);steps[j]=step;
                if(step.Parent!=(target==root) || (step.Parent && name==root))throw RefuseStar("invalid active parent site");
                if(step.Star)hasStar=true;else hasNames=true;
                if(step.Parent)foreach(var pair in step.Names)watched!.Add(pair.Key);
                names[j]=target;
            }
            nodes.Add(name,new(PyModules.StarCode(name,root,name==root),new PyCompiledModuleCode[names.Length],steps,name==root?watched:null));
        }
        if(edges==0 || !nodes.ContainsKey(root) || (mixed && (!hasStar || !hasNames)))throw RefuseStar("empty DAG");
        var indegree=new Dictionary<string,int>(StringComparer.Ordinal);
        foreach(var n in raw.Keys)indegree[n]=0;
        foreach(var (owner,targets) in raw)
        {
            var ns=nodes[owner].Sources;
            for(int i=0;i<targets.Length;i++)
            {
                var target=targets[i];
                if((!IsChild(target) && !(mixed && target==root)) || !nodes.TryGetValue(target,out var src))throw RefuseStar("unproven DAG endpoint");
                ns[i]=src.Code;
                if(target!=root)indegree[target]++;
            }
        }
        // 仅从根入队；孤立分量、回边、伪根，即使各节点都登记也不会获得权限。
        var queue=new Queue<string>();
        queue.Enqueue(root);
        int reached=0;var depth=new Dictionary<string,int>(StringComparer.Ordinal){{root,0}};
        while(queue.TryDequeue(out var n))
        {
            reached++;
            foreach(var t in raw[n])
            {
                if(mixed && t==root)continue;
                if(mixed){int d=depth[n]+1;if(d>64)throw RefuseStar("mixed graph depth exceeds limit");if(!depth.TryGetValue(t,out int before) || d>before)depth[t]=d;}
                if(--indegree[t]==0)queue.Enqueue(t);
            }
        }
        if(reached!=nodes.Count)throw RefuseStar("cyclic or unreachable DAG");
        StarDags??=new();
        if(!StarDags.TryAdd(key,nodes))throw RefuseStar("duplicate DAG");
    }

    /// <summary>真实接收方独立消费站点。兄弟导入依然核查原父包挂接，但只写当前接收方。</summary>
    public static void ImportPackageStarDag(object context,string owner,string source,long site)=>ImportDagSite(context,owner,source,site,null);
    /// <summary>执行已冻结的单个真实语句；不允许纯星号入口借用混合授权。</summary>
    public static void ImportMixedSite(object context,string owner,string source,long site,string recipe)=>ImportDagSite(context,owner,source,site,recipe);
    private static void ImportDagSite(object context,string owner,string source,long site,string? recipe)
    {
        var ex=Context(context);
        var code=ex.State.Code??throw RefuseStar("non-code DAG receiver");
        string root=code.Package;
        var rootCode=PyModules.StarCode(root,root,true);
        if(PyProvider.Current is not null || !ReferenceEquals(ex.Builtins,PyModuleBuiltins.Default) ||
            StarDags is null || !StarDags.TryGetValue(rootCode,out var nodes) ||
            !nodes.TryGetValue(owner,out var node) || !ReferenceEquals(code,node.Code))
            throw RefuseStar("unbound DAG receiver");
        var dest=StarGlobals(code,ex.State);
        if(DagCursors is null || !DagCursors.TryGetValue(ex.State,out var active) || !ReferenceEquals(active.Context,ex) || !ReferenceEquals(active,CurrentDag) || active.Thread!=Environment.CurrentManagedThreadId)
            throw RefuseStar("inactive DAG receiver");
        var cursor=active.Cursor;
        if(cursor.Busy || cursor.Failed || cursor.Next!=site || (ulong)site>=(ulong)node.Sources.Length)
        {cursor.Failed=true;throw RefuseStar("wrong DAG site");}
        cursor.Busy=true;
        try
        {
            var src=node.Sources[cursor.Next];
            var step=node.Steps?[cursor.Next];
            if(step?.Text!=recipe || src.Name!=source || !ReferenceEquals(src,PyModules.StarCode(source,root,step?.Parent==true)))throw RefuseStar("changed DAG source or binding recipe");
            ImportGuard(context);
            if(RelativePackage(ex.State)!=root)throw RefuseStar("changed relative DAG root");
            PyDict Parent()
            {
                if(!PyModules.TryCached(root,out var parent) || !States.TryGetValue(parent,out var st))throw RefuseStar("missing DAG root");
                return StarGlobals(rootCode,parent.State==1?st:null);
            }
            var parent=Parent();
            if(step?.Parent==true)
            {
                ReadActiveParent(active,rootCode,parent,dest,step);
                cursor.Next++;return;
            }
            string child=source[(root.Length+1)..];
            bool cached=PyModules.TryCached(source,out var before);
            if(cached){_=StarGlobals(src,null);if(step is not null)CheckMixedCompletion(before!,nodes[source]);}
            if(parent.TryGet(child,out var prior) && (!cached || !ReferenceEquals(prior,before)))throw RefuseStar("noncanonical DAG child");
            var loaded=PyModules.ImportDagSource(source,root,rootCode);
            // 调用真实导入会运行节点，不能复用旧根、写到旧接收方或使用伪造的缓存、注册或父属性。
            if(cursor.Failed || PyProvider.Current is not null || !ReferenceEquals(parent,Parent()) ||
                !ReferenceEquals(dest,StarGlobals(code,ex.State)) || !PyModules.TryCached(source,out var now) ||
                !ReferenceEquals(now,loaded) || (parent.TryGet(child,out var attached)?!ReferenceEquals(attached,loaded):!ReferenceEquals(before,loaded)))
                throw RefuseStar("changed DAG endpoint");
            ImportGuard(context);
            if(step is not null)CheckMixedCompletion(loaded,nodes[source]);
            var values=StarGlobals(src,null);
            if(ReferenceEquals(dest,values))throw RefuseStar("cyclic DAG namespace");
            if(step is {Star:false})ReadNamedSource(active,dest,src,loaded,values,step);
            else TransferPackageExports(dest,loaded,values,source);
            cursor.Next++;
        }
        catch{cursor.Failed=true;throw;}
        finally{cursor.Busy=false;}
    }
}

// 有其它试点注册时也不能把普通模块错误绑定到 DAG；未选程序不触碰注册表。
public static partial class PyModules
{
    internal static bool TryStarDagRoot(string root,out PyCompiledModuleCode? code)
    {
        code=null;
        if(!Registry.TryGetValue(root,out var info) || info.InstanceCode is not {StockEntry:false,StockModule:false,IsPackage:true} candidate || candidate.Name!=root || candidate.Package!=root)return false;
        code=candidate;
        return true;
    }
}

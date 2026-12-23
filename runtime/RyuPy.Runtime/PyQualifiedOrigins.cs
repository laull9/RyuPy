// 跨层来源实验，仅独立编译期开关编入。链接计划冷绑定不可变代码；注册替换、缓存伪造均无权。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private sealed class OriginNode(PyCompiledModuleCode code)
    {
        internal readonly PyCompiledModuleCode Code=code;
        // 仅跟踪图中后续活跃父读确实请求的键；不能因字典已有同名值自行签发。
        internal HashSet<string>? Watched;
        internal bool ValueFlow,PackageFromList,ModuleValues;
        internal OriginNode? Parent;
        internal PyCompiledModuleCode[] Lineage=[];
        internal OriginSite[] Sites=[];
    }
    private sealed record OriginSite(string Target,OriginNode? Source,MixedStep Step,PyModules.INativeNames? Native){
        internal OriginNode?[]? ActiveChildren;
        internal bool ResolvedPackage;
    }
    private sealed record OriginPublication(MixedPublication Proof,PyModules.INativeNames? Native=null,WeakReference<PyModule>? Instance=null);
    private sealed class OriginFrame(OriginNode node,PyModuleExecutionContext context,OriginFrame? outer)
    {
        internal readonly OriginNode Node=node;
        internal readonly PyModuleExecutionContext Context=context;
        internal readonly OriginFrame? Outer=outer;
        internal readonly Dictionary<string,OriginPublication> Writes=new(StringComparer.Ordinal);
        internal int Next;
        internal bool Busy,Poison;
    }
    private static readonly ConditionalWeakTable<PyCompiledModuleCode,OriginNode> Origins=new();
    private static readonly ConditionalWeakTable<PyModuleInstanceState,OriginNode> CompletedOrigins=new();
    // 以完成时的真实实例状态作弱键，不延长来源对象或失败代际的寿命。
    private static readonly ConditionalWeakTable<PyModuleInstanceState,Dictionary<string,OriginPublication>> CompletedPublications=new();
    [ThreadStatic] private static OriginNode? WantedOrigin;
    [ThreadStatic] private static OriginFrame? ActiveOrigin;
    // 独立摄入编译器结果，不触碰普通注册。先核验所有来源和父路径，再一次性建立同一组真实代码引用。
    /// <summary>冷绑定同一源码树的真实代码与结构祖先；不执行正文。</summary>
    public static void BindQualifiedOrigins(string root,string tape)=>BindOriginsCore(root,tape,false);

    /// <summary>另一个显式入口接受带标记的原生逐键请求；旧来源模式始终拒绝该记录。</summary>
    public static void BindQualifiedNativeNames(string root,string tape)=>BindOriginsCore(root,tape,true);
    private static void BindOriginsCore(string root,string tape,bool allowNative,PyCompiledModuleCode[]? lineage=null,bool catalog=false,bool ancestorSearch=false,bool valueFlow=false,bool tree=false,bool packageFromList=false,bool moduleValues=false)
    {
        if(PyProvider.Current is not null || (lineage is null ? root.Contains('.') || !Ident(root) : !root.Contains('.')) || root=="__main__" || tape.Length>1024*1024)
            throw RefuseStar("invalid qualified origin root");
        var nodes=new Dictionary<string,OriginNode>(StringComparer.Ordinal);
        var rows=new Dictionary<string,string>(StringComparer.Ordinal);
        var rootCode=PyModules.StarCode(root,root,true);
        if(!Path.IsPathFullyQualified(rootCode.File) || Path.GetFileName(rootCode.File)!="__init__.py")throw RefuseStar("unlocated qualified root");
        string rootDir=Path.GetDirectoryName(rootCode.File)!;
        foreach(string row in tape.Split(';')){
            var fields=row.Split('|');
            if(fields.Length!=3 || fields[0] is not ("p" or "m") || nodes.Count>=1024)throw RefuseStar("malformed qualified origin row");
            string name=fields[1]; bool pkg=fields[0]=="p";
            var pieces=name.Split('.');
            if(pieces.Length>64 || (name!=root && !name.StartsWith(root+".",StringComparison.Ordinal)) || Array.Exists(pieces,p=>!Ident(p)) || PyModules.TryCached(name,out _))
                throw RefuseStar("invalid or warm qualified source");
            int dot=name.LastIndexOf('.');
            if(name==root && !pkg)throw RefuseStar("not a source package root");
            string owner=pkg?name:name[..dot];
            var code=PyModules.StarCode(name,owner,pkg);
            string tail=name==root?"":name[(root.Length+1)..].Replace('.',Path.DirectorySeparatorChar);
            string file=pkg?Path.Combine(rootDir,tail,"__init__.py"):Path.Combine(rootDir,tail+".py");
            if(!string.Equals(file,code.File,StringComparison.Ordinal) || !nodes.TryAdd(name,new(code){ValueFlow=valueFlow,PackageFromList=packageFromList,ModuleValues=moduleValues}))throw RefuseStar("noncanonical code location or duplicate source");
            rows.Add(name,fields[2]);
        }
        if(!nodes.ContainsKey(root))throw RefuseStar("missing actual root");
        int total=0;
        foreach(var (name,node) in nodes){
            int dot=name.LastIndexOf('.');
            if(name!=root && dot>=0 && (!nodes.TryGetValue(name[..dot],out node.Parent) || !node.Parent.Code.IsPackage))throw RefuseStar("missing source parent");
            if(rows[name].Length==0)continue;
            var sites=rows[name].Split(',');total+=sites.Length;
            if(total>1024)throw RefuseStar("too many qualified origin sites");
            node.Sites=new OriginSite[sites.Length];
            for(int i=0;i<sites.Length;i++){
                var parts=sites[i].Split('!');
                if(parts.Length!=2)throw RefuseStar("unknown qualified site source");
                var step=MixedStep.Decode(parts[1],valueFlow,moduleValues);
                if(step.ModuleObject){
                    if(!moduleValues || lineage is not null || !nodes.TryGetValue(parts[0],out var dependency))throw RefuseStar("unqualified ordinary import source");
                    var path=parts[0].Split('.');var (key,alias)=step.Names[0];
                    if(key!=(step.RootObject?path[0]:path[^1]) || (step.RootObject && (path.Length<2 || key!=alias)))throw RefuseStar("wrong module binding role");
                    // 仅观察属性链的真实组成名；用于核验公开重绑，不把模块值当属性读取许可。
                    for(int k=1;k<path.Length;k++){
                        if(!nodes.TryGetValue(string.Join('.',path,0,k),out var up) || !up.Code.IsPackage)throw RefuseStar("uncertified ordinary import prefix");
                        up.Watched??=new(StringComparer.Ordinal);up.Watched.Add(path[k]);
                    }
                    node.Sites[i]=new(parts[0],dependency,step,null);continue;
                }
                if(step.Copies){
                    if(parts[0]!=name || !valueFlow)throw RefuseStar("module value is not local to the actual owner");
                    node.Watched??=new(StringComparer.Ordinal);
                    foreach(var (key,alias) in step.Names){node.Watched.Add(key);node.Watched.Add(alias);}
                    node.Sites[i]=new(name,node,step,null);continue;
                }
                if(parts[0].StartsWith('#')){
                    var n=parts[0][1..];
                    if(!allowNative || nodes.ContainsKey(n) || step.Star || step.Parent)throw RefuseStar("unexpected native named source");
                    var keys=Array.ConvertAll(step.Names,p=>p.Item1);
                    if(n.Contains('.') && (!catalog || !PyNativeModules.HasRegistryRequest(n) || (!tree && n.IndexOf('.')!=n.LastIndexOf('.'))))throw RefuseStar("unexpected registry package request");
                    node.Sites[i]=new(n,null,step,n.Contains('.')?(tree?PyModules.BindRegistryTreeNames(n,keys):PyModules.BindCatalogNames(n,keys)):PyModules.NativeDictionaryNames.Bind(n,keys));continue;
                }
                if(!nodes.TryGetValue(parts[0],out var source))throw RefuseStar("unknown qualified site source");
                if(step.Parent && (!source.Code.IsPackage || (name!=parts[0] && !name.StartsWith(parts[0]+".",StringComparison.Ordinal))))throw RefuseStar("not an active structural ancestor");
                bool resolvedPackage=packageFromList && source.Code.IsPackage && !step.Star;
                if(step.Parent || resolvedPackage){source.Watched??=new(StringComparer.Ordinal);foreach(var (key,_) in step.Names)source.Watched.Add(key);}
                var site=new OriginSite(parts[0],source,step,null){ResolvedPackage=resolvedPackage};node.Sites[i]=site;
                if(resolvedPackage || (step.Parent && (ReferenceEquals(source,node) || ancestorSearch))){
                    var choices=Array.ConvertAll(step.Names,p=>nodes.TryGetValue(source.Code.Name+"."+p.Item1,out var child)?child:null);
                    if(!resolvedPackage && ReferenceEquals(source,node) && Array.Exists(choices,c=>c is null))throw RefuseStar("self fromlist requires each direct hard source");
                    if(resolvedPackage || Array.Exists(choices,c=>c is not null))site.ActiveChildren=choices;
                }
            }
        }
        ProveQualifiedCold(nodes[root],nodes.Count);
        lock(Origins){
            foreach(var n in nodes.Values)if(LineageCodes.TryGetValue(n.Code,out _) || Origins.TryGetValue(n.Code,out _) || HasStarDag(n.Code) || !ReferenceEquals(n.Code,PyModules.StarCode(n.Code.Name,n.Code.Package,n.Code.IsPackage)))throw RefuseStar("rebound qualified source");
            if(lineage is not null){
                foreach(var code in lineage)if(Origins.TryGetValue(code,out _) || HasStarDag(code) || !ReferenceEquals(code,PyModules.StarCode(code.Name,code.Package,true)))throw RefuseStar("ancestor acquired endpoint authority");
                nodes[root].Lineage=lineage;
                foreach(var code in lineage)LineageCodes.GetValue(code,static _=>new object());
            }
            foreach(var n in nodes.Values)Origins.Add(n.Code,n);
        }
    }
    private static bool Ident(string s)=>s.Length!=0 && !char.IsAsciiDigit(s[0]) && Array.TrueForAll(s.ToCharArray(),c=>char.IsAsciiLetterOrDigit(c)||c=='_');
    internal static void CheckUnplannedOriginImport()
    {
        if(ActiveOrigin is not {} a)return;
        a.Poison=true;throw RefuseStar("unplanned qualified initialization import");
    }
    private static bool RunQualifiedOrigin(PyCompiledModuleCode code,PyModuleExecutionContext ctx,bool registered)
    {
        if(!Origins.TryGetValue(code,out var node))return false;
        if(!registered || !ReferenceEquals(ctx.Builtins,PyModuleBuiltins.Default) || PyProvider.Current is not null
           || (node.Parent is null ? ActiveOrigin is not null || WantedOrigin is not null : !ReferenceEquals(WantedOrigin,node) || ActiveOrigin is not { Busy:true,Poison:false }))
            throw RefuseStar("unexpected qualified source transaction");
        var structural=node.Lineage.Length==0?null:CheckLineage(node,null);
        _=StarGlobals(code,ctx.State);
        var outer=ActiveOrigin;var requested=WantedOrigin;
        var frame=new OriginFrame(node,ctx,outer);ActiveOrigin=frame;WantedOrigin=null;
        try{
            code.Execute(ctx);
            if(frame.Poison || frame.Busy || frame.Next!=node.Sites.Length)throw RefuseStar("incomplete qualified source initialization");
            _=StarGlobals(code,ctx.State);
            if(structural is not null)_=CheckLineage(node,structural);
            if(node.PackageFromList && node.Watched is not null && !CompletedPublications.TryAdd(ctx.State,frame.Writes))throw RefuseStar("duplicate package publication generation");
            if(!CompletedOrigins.TryAdd(ctx.State,node))throw RefuseStar("duplicate qualified source completion");
        }finally{ActiveOrigin=outer;WantedOrigin=requested;}
        return true;
    }
    // 暖缓存必须是本计划原生初始化成功的那一代；活跃对象则必须在当前线程的真实调用链上。
    private static PyDict OriginValues(OriginNode source,PyModule value,bool activeOk=false)
    {
        if(!PyModules.TryCached(source.Code.Name,out var current) || !ReferenceEquals(value,current) || !States.TryGetValue(value,out var state))throw RefuseStar("replaced qualified source cache");
        if(value.State==1 && activeOk){
            for(var f=ActiveOrigin;f is not null;f=f.Outer)if(ReferenceEquals(f.Node,source) && ReferenceEquals(f.Context.State,state) && !f.Poison)return StarGlobals(source.Code,state);
        }else if(value.State==2 && CompletedOrigins.TryGetValue(state,out var prior) && ReferenceEquals(prior,source))return StarGlobals(source.Code,null);
        throw RefuseStar("uncertified qualified source generation");
    }
}
#endif

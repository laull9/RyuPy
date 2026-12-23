// 祖先沿原默认的真实导入事务执行，可有正常的 try / 模块缺失钩子 / 副作用；不把任何祖先变成星号来源。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.IO;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private static readonly ConditionalWeakTable<PyCompiledModuleCode,object> LineageCodes=new();
    private static readonly ConditionalWeakTable<PyModule,PyCompiledModuleCode> LineageCompleted=new();
    // 若普通祖先捕获了“尚未完成的祖先”拒绝，也不能在 except 后伪造一次成功的初始化。
    private sealed class StructuralFrame(PyCompiledModuleCode code,PyModule module,StructuralFrame? outer):IDisposable
    {
        internal readonly PyCompiledModuleCode Code=code;
        internal readonly PyModule Module=module;
        internal readonly StructuralFrame? Outer=outer;
        internal bool Poison;
        public void Dispose()=>ActiveStructure=Outer;
    }
    [ThreadStatic] private static StructuralFrame? ActiveStructure;
    internal static IDisposable? BeginLineage(PyCompiledModuleCode? code,PyModule module)
    {
        if(code is not {IsPackage:true} || !LineageCodes.TryGetValue(code,out _))return null;
        return ActiveStructure=new(code,module,ActiveStructure);
    }
    internal static void NoteLineageComplete(PyCompiledModuleCode code,PyModule module)
    {
        if(!LineageCodes.TryGetValue(code,out _))return;
        if(ActiveStructure is not {} frame || !ReferenceEquals(frame.Code,code) || !ReferenceEquals(frame.Module,module) || frame.Poison)
            throw RefuseStar("incomplete structural ancestor transaction");
        LineageCompleted.Add(module,code);
    }

    /// <summary>将已独立签发的普通结构祖先与嵌套限定根区分。绑定过程不会导入模块，也不会查用户属性。</summary>
    public static void BindQualifiedLineage(string root,string payload)=>BindLineageCore(root,payload,false);
    /// <summary>独立原生目录/别名请求；没有启动握手和逐站点真注册证明不能消费。</summary>
    public static void BindQualifiedRegistry(string root,string payload)
    {
        if(!PyNativeModules.RegistryPrepared)throw RefuseStar("no registry startup request");
        if(root.Contains('.'))BindLineageCore(root,payload,true);else BindOriginsCore(root,payload,true,catalog:true);
    }
    /// <summary>仅此入口允许祖先逐项选择真实已发布绑定或已登记的直接源码；不授予外部 finder。</summary>
    public static void BindQualifiedParentSearch(string root,string payload){
        bool catalog=PyNativeModules.RegistryPrepared;
        if(root.Contains('.'))BindLineageCore(root,payload,catalog,true);else BindOriginsCore(root,payload,true,catalog:catalog,ancestorSearch:true);
    }
    /// <summary>仅此模式消费源于同一真实模块实例的有序值发布。</summary>
    public static void BindQualifiedValueFlow(string root,string payload){
        bool catalog=PyNativeModules.RegistryPrepared;
        if(root.Contains('.'))BindLineageCore(root,payload,catalog,true,true);
        else BindOriginsCore(root,payload,true,catalog:catalog,ancestorSearch:true,valueFlow:true);
    }
    /// <summary>只有真正的登记树握手才可导入多级原生叶；不把点分名称升级成包。</summary>
    public static void BindQualifiedRegistryTree(string root,string payload){
        bool catalog=PyNativeModules.RegistryTreePrepared;
        if(root.Contains('.'))BindLineageCore(root,payload,catalog,true,true,true);
        else BindOriginsCore(root,payload,true,catalog:catalog,ancestorSearch:true,valueFlow:true,tree:true);
    }
    /// <summary>依照同一真实解析包和代际为绝对、相对具名站点签收。旧模式仍只认原合同。</summary>
    public static void BindQualifiedPackageFromList(string root,string payload){
        bool catalog=PyNativeModules.RegistryTreePrepared;
        if(root.Contains('.'))BindLineageCore(root,payload,catalog,true,true,true,true);
        else BindOriginsCore(root,payload,true,catalog:catalog,ancestorSearch:true,valueFlow:true,tree:true,packageFromList:true);
    }
    /// <summary>普通模块导入站点具有单独的 ABI，不能签发随后通过该变量进行的属性访问。</summary>
    public static void BindQualifiedModuleObjects(string root,string payload){
        bool catalog=PyNativeModules.RegistryTreePrepared;
        if(root.Contains('.'))BindLineageCore(root,payload,catalog,true,true,true,true,true);
        else BindOriginsCore(root,payload,true,catalog:catalog,ancestorSearch:true,valueFlow:true,tree:true,packageFromList:true,moduleValues:true);
    }
    private static void BindLineageCore(string root,string payload,bool catalog,bool ancestorSearch=false,bool valueFlow=false,bool tree=false,bool packageFromList=false,bool moduleValues=false)
    {
        if(PyProvider.Current is not null || payload.Length>1024*1024 || root.Length>4096)throw RefuseStar("invalid structural lineage");
        int slash=payload.IndexOf('/');
        if(slash<=0 || slash!=payload.LastIndexOf('/'))throw RefuseStar("invalid structural lineage tape");
        var parts=root.Split('.');var requested=payload[..slash].Split(',');
        if(parts.Length is <2 or >64 || requested.Length!=parts.Length-1 || Array.Exists(parts,s=>!Ident(s)) || parts[0]=="__main__")throw RefuseStar("incomplete structural lineage");
        var code=PyModules.StarCode(root,root,true);
        string? parentDir=Path.GetDirectoryName(code.File);
        var lineage=new PyCompiledModuleCode[requested.Length];
        for(int i=requested.Length-1;i>=0;i--){
            string expected=string.Join('.',parts,0,i+1);
            if(requested[i]!=expected || PyModules.TryCached(expected,out _) || parentDir is null ||
                Path.GetFileName(parentDir)!=parts[i+1] || (parentDir=Path.GetDirectoryName(parentDir)) is null)throw RefuseStar("wrong structural ancestor name/path");
            var ancestor=PyModules.StarCode(expected,expected,true);
            if(ancestor.File!=Path.Combine(parentDir,"__init__.py"))throw RefuseStar("wrong structural ancestor location");
            lineage[i]=ancestor;
        }
        BindOriginsCore(root,payload[(slash+1)..],true,lineage,catalog,ancestorSearch,valueFlow,tree,packageFromList,moduleValues);
    }

    // 只读原字典，不会触发 PEP562。祖先可有 __getattr__，但任何站点均不能据此读它的键。
    // 重新核验整链代际、包物理位置、父子挂接；活跃/已失败/伪造模块不可当作成功的普通祖先。
    private static PyModule[] CheckLineage(OriginNode root,PyModule[]? prior)
    {
        bool premature=false;
        for(var f=ActiveStructure;f is not null;f=f.Outer)foreach(var code in root.Lineage)if(ReferenceEquals(code,f.Code)){f.Poison=true;premature=true;break;}
        if(premature)throw RefuseStar("incomplete structural ancestor transaction");
        var seen=prior??new PyModule[root.Lineage.Length];
        PyDict? previous=null;
        for(int i=0;i<root.Lineage.Length;i++){
            var code=root.Lineage[i];
            if(PyProvider.Current is not null || !ReferenceEquals(code,PyModules.StarCode(code.Name,code.Name,true))
                || !PyModules.TryCached(code.Name,out var m) || m.State!=2 || m.ForeignObject is not null
                || !LineageCompleted.TryGetValue(m,out var issued) || !ReferenceEquals(issued,code)
                || !OwnsNativePackageCode(m,code) || !TryNativePackageGlobals(m,out var globals)
                || m.Metadata?.Spec is not {} spec || (prior is not null && !ReferenceEquals(m,prior[i])))throw RefuseStar("incomplete structural ancestor transaction");
            foreach(var key in globals.Keys)if(key is not string)throw RefuseStar("non-string ancestor namespace key");
            if(!globals.TryGet("__name__",out var n)||n is not string name||name!=code.Name
                || !globals.TryGet("__package__",out var p)||p is not string package||package!=code.Package
                || !globals.TryGet("__spec__",out var s)||!ReferenceEquals(s,spec)||!PyModuleSpec.IsOriginal(spec)
                || !globals.TryGet("__path__",out var path)||!m.Metadata.SearchPathUnchanged(path))throw RefuseStar("changed structural package metadata");
            string child=code.Name[(code.Name.LastIndexOf('.')+1)..];
            if(previous is not null && (!previous.TryGet(child,out var actual)||!ReferenceEquals(actual,m)))throw RefuseStar("detached structural ancestor");
            seen[i]=m;previous=globals;
        }
        if(previous is null || previous.TryGet(root.Code.Name[(root.Code.Name.LastIndexOf('.')+1)..],out _))throw RefuseStar("shadowed structural root attachment");
        return seen;
    }
}
#endif

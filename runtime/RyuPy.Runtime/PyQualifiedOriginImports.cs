// 逐层使用同一个正常导入事务。祖先返回后必须重查目标，不因公开属性同名就信任模块或对象。
#if RYUPY_NATIVE_ORIGIN
using System;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private static PyModule OriginLoad(OriginNode source,bool structural=false,bool objectRoute=false)
    {
        var code=source.Code;
        if(!ReferenceEquals(code,PyModules.StarCode(code.Name,code.Package,code.IsPackage)) || PyProvider.Current is not null)
            throw RefuseStar("qualified origin registration changed");
        if(source.Parent is not {} up){
            if(!structural || !PyModules.TryCached(code.Name,out var root))throw RefuseStar("forbidden root backedge");
            _=OriginValues(source,root,true);return root;
        }
        // 有缓存仍复核实际父链；只有结构性查父允许活跃实例，普通来源边不能重复进入。
        var parent=OriginLoad(up,true,objectRoute);
        var dict=OriginValues(up,parent,true);string child=code.Name[(up.Code.Name.Length+1)..];
        if(PyModules.TryCached(code.Name,out var warm)){
            _=OriginValues(source,warm,structural);
            if(dict.TryGet(child,out var before) && !ReferenceEquals(before,warm)){
                // 普通 IMPORT_NAME 检查原缓存所得规范叶；后继绑定仍必须读真实父属性，不得伪造物理叶。
                if(!objectRoute)throw RefuseStar("qualified warm source attachment changed");
                _=ObservedPackageMember(up,parent,dict,child,before);
            }
            return warm;
        }
        if(dict.TryGet(child,out _))throw RefuseStar("shadowed cold qualified source");
        var saved=WantedOrigin; WantedOrigin=source;
        PyModule loaded;
        try { loaded=PyModules.ImportQualifiedWithParent(code,parent,up.Code); }
        finally { WantedOrigin=saved; }
        if(ActiveOrigin is not {Busy:true,Poison:false} || !ReferenceEquals(dict,OriginValues(up,parent,true)) || !dict.TryGet(child,out var attached) || !ReferenceEquals(attached,loaded))
            throw RefuseStar("lost qualified source or parent attachment");
        _=OriginValues(source,loaded);return loaded;
    }
    /// <summary>从本次真实初始化器按语句序号完成已认证的命名或星号导入。</summary>
    public static void ImportQualifiedSite(object context,string owner,string target,long site,string recipe)
        => ImportQualifiedSiteCore(context,owner,target,site,recipe,false);
    /// <summary>普通 import 只发布一个模块值或实际父属性；复合语句的每个 alias 独立完成。</summary>
    public static void ImportQualifiedModuleObject(object context,string owner,string target,long site,string recipe)
        => ImportQualifiedSiteCore(context,owner,target,site,recipe,true);
    private static void ImportQualifiedSiteCore(object context,string owner,string target,long site,string recipe,bool moduleObject)
    {
        var ex=Context(context);
        var a=ActiveOrigin ?? throw RefuseStar("no qualified initializer");
        if(a.Poison || a.Busy || !ReferenceEquals(a.Context,ex) || a.Node.Code.Name!=owner || a.Next!=site || (ulong)site>=(ulong)a.Node.Sites.Length)
        {a.Poison=true;throw RefuseStar("wrong qualified site");}
        a.Busy=true;
        try{
            var row=a.Node.Sites[a.Next];var src=row.Source;var step=row.Step;
            if(step.Copies || step.ModuleObject!=moduleObject || row.Target!=target || step.Text!=recipe || PyProvider.Current is not null)throw RefuseStar("qualified site changed");
            var dest=StarGlobals(a.Node.Code,ex.State);ImportGuard(context);
            if(RelativePackage(ex.State)!=a.Node.Code.Package)throw RefuseStar("qualified source package changed");
            if(step.ModuleObject){
                if(!a.Node.ModuleValues || src is null || row.Native is not null)throw RefuseStar("invalid ordinary import object");
                var (value,proof)=ReadQualifiedModuleObject(a,src,step);
                if(a.Poison || !ReferenceEquals(dest,StarGlobals(a.Node.Code,ex.State)))throw RefuseStar("ordinary import changed receiver");
                ImportGuard(context);Write(step.Names[0].Alias,value,proof);
            }else if(row.Native is {} authority){
                if(src is not null || step.Parent || step.Star)throw RefuseStar("wrong native import shape");
                var module=authority.Import();var generation=new WeakReference<PyModule>(module);
                if(a.Poison || !ReferenceEquals(dest,StarGlobals(a.Node.Code,ex.State)))throw RefuseStar("native import changed receiver");
                ImportGuard(context);
                foreach(var (key,alias) in step.Names){
                    var v=authority.Read(module,key);
                    Write(alias,v,new(new(v is null?null:new(v),null,null,key),authority,generation));
                }
            }else if(src is null)throw RefuseStar("missing source identity");
            else if(row.ActiveChildren is {} children){
                ImportQualifiedFromPackage(a,src,dest,step,children,row.ResolvedPackage,Write);
            }else if(step.Parent){
                var parent=a.Outer;
                while(parent is not null && !ReferenceEquals(parent.Node,src))parent=parent.Outer;
                if(parent is not {Busy:true,Poison:false} || !PyModules.TryCached(target,out var loaded))throw RefuseStar("no active qualified parent");
                var values=OriginValues(src,loaded,true);
                object? Read(string key)=>ReadQualifiedPublication(parent,values,key);
                foreach(var (key,_) in step.Names)_=Read(key);
                foreach(var (key,alias) in step.Names)Write(alias,Read(key),parent.Writes[key]);
            }else{
                var loaded=OriginLoad(src);
                if(a.Poison || !ReferenceEquals(dest,StarGlobals(a.Node.Code,ex.State)))throw RefuseStar("qualified receiver changed");
                ImportGuard(context);
                var values=OriginValues(src,loaded);
                if(step.Star){
                    if(src.Code.IsPackage && values.TryGet("__all__",out _))throw RefuseStar("package __all__ discovery not certified");
                    // 只在真实读取和绑定成功后换证。相同对象的重复导出仍改变签发者；
                    // 未覆盖键保留旧证明。失败不产生后续键的凭据，重试使用新帧。
                    TransferPackageExports(dest,loaded,values,target,a.Node.Watched is null?null:(key,v)=>{
                        if(a.Node.Watched.Contains(key))a.Writes[key]=new(new(v is null?null:new(v),src.Code,new(values),key));
                    });
                }else{
                    if(src.Code.IsPackage)foreach(var (key,_) in step.Names)if(!values.TryGet(key,out _))throw RefuseStar("unknown qualified package fromlist child");
                    foreach(var (key,alias) in step.Names){
                        if(!values.TryGet(key,out _) && PyModules.TryCached(target+"."+key,out _))throw RefuseStar("unknown qualified cached child");
                        var v=PyModules.ReadActualFromList(loaded,values,key);
                        Write(alias,v,new(new(v is null?null:new(v),src.Code,new(values),key)));
                    }
                }
            }
            a.Next++;
            void Write(string key,object? value,OriginPublication receipt){
                if(!dest.TryGet(key,out var old) || ((row.ActiveChildren is not null || a.Node.ModuleValues) && !ReferenceEquals(old,value) && IsPinnedQualifiedMember(old)) || (a.Node.ValueFlow && OldOriginStillHeld(a,dest,key,old)) || NeedsStarWrite(old,value))dest.Set(key,value);
                if(a.Node.Watched?.Contains(key)==true)a.Writes[key]=receipt;
            }
        }catch{a.Poison=true;throw;}finally{a.Busy=false;}
    }
}
public static partial class PyModules
{
    // 资格与真正的注册再核验在同一调用栈；不进入候选发现或 provider，再复用常规初始化及失败清理。
    internal static PyModule ImportQualifiedWithParent(PyCompiledModuleCode code,PyModule parent,PyCompiledModuleCode parentCode)
    {
        string name=code.Name, parentName=parentCode.Name;
        bool Current()=>PyProvider.Current is null && Cache.TryGetValue(parentName,out var actual) && ReferenceEquals(actual,parent)
            && PyModuleInstances.OwnsNativePackageCode(parent,parentCode) && Registry.TryGetValue(name,out var reg) && ReferenceEquals(reg.InstanceCode,code);
        if(!Current() || Cache.ContainsKey(name) || !Registry.TryGetValue(name,out var registration))throw new PyNotImplementedError("changed qualified cold import");
        string child=name[(parentName.Length+1)..];RequireSourceImportPath(name,parent,child,registration);
        if(!Current() || Cache.ContainsKey(name))throw new PyNotImplementedError("changed qualified source after path validation");
        return InitializeRegisteredModule(name,parent,child,registration);
    }
}
#endif

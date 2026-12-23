// 模块赋值不同于导入；从同一个当前实例一次读取 RHS，再按源码从左到右逐个写入。
#if RYUPY_NATIVE_ORIGIN
using System;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    // 已知另一个真实、仍缓存的来源持有旧值，目标重新绑定不会是最后一次释放。
    // 绝不通过 Equals、类型名或弱引用仍未清理来推导析构时序。
    private static bool OldOriginStillHeld(OriginFrame f,PyDict dest,string name,object? old){
        if(!f.Writes.TryGetValue(name,out var p) || !p.Proof.Same(old) ||
           (p.Native is null && (p.Proof.Issuer is null || ReferenceEquals(p.Proof.Issuer,f.Node.Code))))return false;
        try{return ReferenceEquals(old,ReadQualifiedPublication(f,dest,name));}catch(PyNotImplementedError){return false;}
    }
    /// <summary>专用 ABI：不是导入，不运行查找器、__getattr__、运算符或工厂。</summary>
    public static void PublishQualifiedValueSite(object context,string owner,string target,long site,string recipe){
        var ex=Context(context);var a=ActiveOrigin ?? throw RefuseStar("no active value owner");
        if(!a.Node.ValueFlow || a.Poison || a.Busy || !ReferenceEquals(a.Context,ex) || a.Node.Code.Name!=owner || owner!=target ||
          a.Next!=site || (ulong)site>=(ulong)a.Node.Sites.Length){a.Poison=true;throw RefuseStar("wrong value owner or position");}
        a.Busy=true;
        try{
            var row=a.Node.Sites[a.Next];
            if(!row.Step.Copies || !ReferenceEquals(row.Source,a.Node) || row.Step.Text!=recipe || row.Native is not null ||
               PyProvider.Current is not null)throw RefuseStar("wrong value publication site");
            var dest=StarGlobals(a.Node.Code,ex.State);
            var keys=row.Step.Names;string rhs=keys[0].Key;
            // 真实 Python 模块读取；缺名按普通规则抛 NameError，builtin 不会据此取得发布权。
            var value=LoadName(context,rhs);
            if(!ReferenceEquals(value,ReadQualifiedPublication(a,dest,rhs)))throw RefuseStar("changed source of module value");
            var grant=a.Writes[rhs];
            foreach(var (_,name) in keys){
                if(a.Poison || !ReferenceEquals(dest,StarGlobals(a.Node.Code,ex.State)))throw RefuseStar("changed value destination");
                if(!dest.TryGet(name,out var old) || !ReferenceEquals(old,value) &&
                    (OldOriginStillHeld(a,dest,name,old) || NeedsStarWrite(old,value)))dest.Set(name,value);
                a.Writes[name]=grant;
            }
            a.Next++;
        }catch{a.Poison=true;throw;}finally{a.Busy=false;}
    }
}
#endif

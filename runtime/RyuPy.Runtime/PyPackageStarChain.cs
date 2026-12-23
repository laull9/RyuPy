// 从真实注册捕获两个不同的直接子模块；序号绑定到当前包实例，失败/重导不能复用旧游标。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private sealed record StarChain(PyCompiledModuleCode First, PyCompiledModuleCode Second);
    private sealed class StarChainCursor { public int Next; public bool Busy, Failed; }
    private static ConditionalWeakTable<PyCompiledModuleCode, StarChain>? StarChains;
    private static ConditionalWeakTable<PyModuleInstanceState, StarChainCursor>? StarChainCursors;

    /// <summary>仅登记两个不同的冷子模块，不执行或提前公开任何名称。</summary>
    public static void BindPackageStarChain(string owner,string first,string second)
    {
        bool Direct(string child)=>child.StartsWith(owner+".",StringComparison.Ordinal) && child.Length>owner.Length+1 && child.IndexOf('.',owner.Length+1)<0;
        if(PyProvider.Current is not null || owner.Length==0 || owner=="__main__" || owner.Contains('.') || !Direct(first) || !Direct(second) || first==second
            || PyModules.TryCached(owner,out _) || PyModules.TryCached(first,out _) || PyModules.TryCached(second,out _))
            throw RefuseStar("expected two cold direct children");
        var code=PyModules.StarCode(owner,owner,true);
        StarChains??=new();
        if(HasStarDag(code) || StarGraphs?.TryGetValue(code,out _)==true || packageStarPairs?.TryGetValue(code,out _)==true || !StarChains.TryAdd(code,new(PyModules.StarCode(first,owner,false),PyModules.StarCode(second,owner,false))))
            throw RefuseStar("incompatible package star registration");
    }
    /// <summary>在当前包的受证明站点执行下一个子模块星号导入。</summary>
    public static void ImportPackageStarChain(object context,string owner,string source)
    {
        var exec=Context(context);
        var dst=PyModules.StarCode(owner,owner,true);
        // 旧 context 或注册替换在触碰当前游标之前拒绝。
        if(StarChains is null || !StarChains.TryGetValue(dst,out var plan) || PyProvider.Current is not null)throw RefuseStar("unregistered package star chain");
        _=StarGlobals(dst,exec.State);
        StarChainCursors??=new();
        var cursor=StarChainCursors.GetValue(exec.State,static _=>new());
        if(cursor.Failed || cursor.Busy || cursor.Next>=2){cursor.Failed=true;throw RefuseStar("invalid package star position");}
        cursor.Busy=true;
        try
        {
            var expected=cursor.Next==0?plan.First:plan.Second;
            if(source!=expected.Name || !ReferenceEquals(expected,PyModules.StarCode(source,owner,false)))
                throw RefuseStar("wrong source code or package star order");
            ExecutePackageStar(context,owner,source,expected,cursor);
            if(cursor.Failed)throw RefuseStar("reentered package star");
            cursor.Next++;
        }
        catch{cursor.Failed=true;throw;}
        finally{cursor.Busy=false;}
    }
}

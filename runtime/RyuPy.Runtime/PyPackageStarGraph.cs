// 原生包的有限星号站点表。按整数站点核对源代码身份，重复源也不能跳过或重复任何站点。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private static ConditionalWeakTable<PyCompiledModuleCode,PyCompiledModuleCode[]>? StarGraphs;
    private static ConditionalWeakTable<PyModuleInstanceState,StarChainCursor>? GraphCursors;
    /// <summary>在全部原生模块完成冷注册后冻结每个站点实际的子代码；登记不运行源码。</summary>
    public static void BindPackageStarGraph(string owner,string tape)
    {
        if(PyProvider.Current is not null || owner.Length==0 || owner.Contains('.') || owner.Contains(',') || owner=="__main__" || PyModules.TryCached(owner,out _))
            throw RefuseStar("expected cold top-level owner");
        var dst=PyModules.StarCode(owner,owner,true);
        if(HasStarDag(dst) || packageStarPairs?.TryGetValue(dst,out _)==true || StarChains?.TryGetValue(dst,out _)==true || StarGraphs?.TryGetValue(dst,out _)==true)
            throw RefuseStar("other package star registration");
        var names=tape.Split(',');
        if(names.Length>1024)throw RefuseStar("package star graph exceeds limit");
        var byName=new Dictionary<string,PyCompiledModuleCode>(StringComparer.Ordinal);
        var sites=new PyCompiledModuleCode[names.Length];
        for(int i=0;i<names.Length;i++)
        {
            string child=names[i];
            if(!child.StartsWith(owner+".",StringComparison.Ordinal) || child.Length==owner.Length+1 || child.IndexOf('.',owner.Length+1)>=0 || PyModules.TryCached(child,out _))
                throw RefuseStar("expected cold direct source");
            if(!byName.TryGetValue(child,out var code)) byName.Add(child,code=PyModules.StarCode(child,owner,false));
            sites[i]=code;
        }
        StarGraphs??=new();
        if(!StarGraphs.TryAdd(dst,sites))throw RefuseStar("duplicate package star graph");
    }
    /// <summary>每个真实包实例拥有独立游标；同名来源也必须匹配冻结的语句序号。</summary>
    public static void ImportPackageStarGraph(object context,string owner,string source,long site)
    {
        var exec=Context(context);
        var dst=PyModules.StarCode(owner,owner,true);
        if(PyProvider.Current is not null || StarGraphs is null || !StarGraphs.TryGetValue(dst,out var sites))throw RefuseStar("unregistered star graph");
        _=StarGlobals(dst,exec.State);
        GraphCursors??=new();
        var c=GraphCursors.GetValue(exec.State,static _=>new());
        if(c.Busy || c.Failed || site!=c.Next || (ulong)site>=(ulong)sites.Length){c.Failed=true;throw RefuseStar("wrong graph site");}
        c.Busy=true;
        try
        {
            var expected=sites[c.Next];
            if(expected.Name!=source || !ReferenceEquals(expected,PyModules.StarCode(source,owner,false)))throw RefuseStar("changed graph source");
            ExecutePackageStar(context,owner,source,expected,c);
            c.Next++;
        }
        catch{c.Failed=true;throw;}
        finally{c.Busy=false;}
    }
}

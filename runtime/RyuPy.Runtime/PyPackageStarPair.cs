// 显式的“实际包 → 直接普通子模块”星号边；旧实例星号和 Legacy 门均不复用此授权。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private static ConditionalWeakTable<PyCompiledModuleCode,PyCompiledModuleCode>? packageStarPairs;

    /// <summary>登记所有源码后执行，不提前载入或写入包及子模块。</summary>
    public static void BindPackageStarPair(string owner, string source)
    {
        if (PyProvider.Current is not null || owner.Length==0 || owner.Contains('.') || owner=="__main__"
            || !source.StartsWith(owner+".",StringComparison.Ordinal) || source.Length<=owner.Length+1 || source.IndexOf('.',owner.Length+1)>=0
            || PyModules.TryCached(owner,out _) || PyModules.TryCached(source,out _))
            throw RefuseStar("expected cold package and ordinary child");
        var dst=PyModules.StarCode(owner,owner,true);
        var src=PyModules.StarCode(source,owner,false);
        packageStarPairs??=new();
        if(HasStarDag(dst) || StarGraphs?.TryGetValue(dst,out _)==true || StarChains?.TryGetValue(dst,out _)==true || !packageStarPairs.TryAdd(dst,src))throw RefuseStar("duplicate package star pair");
    }

    /// <summary>验证真实包身份、缓存代际和父挂接；名单错误不撤销已写前缀。</summary>
    public static void ImportPackageStarPair(object context,string owner,string source)
    {
        var d=PyModules.StarCode(owner,owner,true);
        if(packageStarPairs is null || !packageStarPairs.TryGetValue(d,out var s) || !ReferenceEquals(s,PyModules.StarCode(source,owner,false)))
            throw RefuseStar("unregistered package star pair");
        ExecutePackageStar(context,owner,source,s);
    }
    // 入口必须先核实具体单边或有序授权；转移阶段只接收登记时捕获的源代码对象。
    private static void ExecutePackageStar(object context,string owner,string source,PyCompiledModuleCode s,StarChainCursor? active=null)
    {
        // 先拒绝陈旧/循环缓存，不能先执行同名替身；既有 helper 再复核 spec、路径、钩子和父挂接。
        if(PyModules.TryCached(source,out _)) _=StarGlobals(s,null);
        var (dst,loaded,src)=LoadStarSource(context,owner,source,true,null,explicitNames:true);
        if(active?.Failed==true)throw RefuseStar("reentered child before transfer");
        TransferPackageExports(dst,loaded,src,source);
    }
    private static void TransferPackageExports(PyDict dst,PyModule loaded,PyDict src,string source,Action<string,object?>? committed=null)
    {
        if(!src.TryGet("__all__",out var all))
        {
            TransferStar(dst,loaded,src,true,committed);
            return;
        }
        if(all is PyList list) {for(int i=0;i<list.Count;i++) Publish(list.GetItem((long)i));}
        else if(all is PyTuple tuple && tuple.GetType()==typeof(PyTuple)){foreach(var name in tuple.Items)Publish(name);}
        else throw RefuseStar("package pair requires exact list or tuple");
        void Publish(object? name)
        {
            if(name is PyStringInstance or IPyForeignObject || name is PyInstance {ForeignInstance:not null})
                throw RefuseStar("non-exact export name");
            if(name is not string key)throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError($"Item in {source}.__all__ must be str, not {PyRepr.TypeName(name)}"));
            var value=loaded.GetAttr(key);
            if(!dst.TryGet(key,out var prior) || NeedsStarWrite(prior,value)) dst.Set(key,value);
            committed?.Invoke(key,value);
        }
    }
}

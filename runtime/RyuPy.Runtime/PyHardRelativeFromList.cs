// 普通硬源相对导入。get 是此实际函数的定义单元所生成的 globals 访问器，不从模块名查字典替代它。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public static partial class PyModules
{
    private static bool RelativeGlobal(PyModuleGet get, string key, out object? value)
    {
        try { value = get(key); return !ReferenceEquals(value, PyUnbound.Instance); }
        catch (PyAttributeError) { value = null; return false; }
    }
    private static string ResolvedHardName(PyModuleGet get, string raw, long level)
    {
        bool hasPackage=RelativeGlobal(get,"__package__",out object? p);
        bool hasSpec=RelativeGlobal(get,"__spec__",out object? spec);
        string package;
        if (hasPackage && p is not (null or PyNone))
        {
            if (!PyStringLayout.TryGet(p,out string text)) throw new PyTypeError("package must be a string");
            if (hasSpec && spec is not (null or PyNone)) {
                object? parent=PyObject.GetAttr(spec,"parent");
                // CP 在决定警告前使用 EQ（不是 NE），包括自定义 parent 的反向比较。
                if (!ReferenceEquals(p,parent) && !PyOps.Compare(PyOps.Eq,p,parent ?? PyNone.Instance)) PyWarnings.RelativeContext(mismatch:true);
            }
            package=text;
        }
        else if (hasSpec && spec is not (null or PyNone))
        {
            object? parent=PyObject.GetAttr(spec,"parent");
            if (!PyStringLayout.TryGet(parent,out string actual)) throw new PyTypeError("__spec__.parent must be a string");
            package=actual;
        }
        else
        {
            PyWarnings.RelativeContext(mismatch:false);
            if (!RelativeGlobal(get,"__name__",out var name)) throw new PyKeyError("'__name__' not in globals");
            if (!PyStringLayout.TryGet(name,out string actual)) throw new PyTypeError("__name__ must be a string");
            if (!RelativeGlobal(get,"__path__",out _)) {
                int dot=actual.LastIndexOf('.');
                if (dot<0) throw new PyImportError("attempted relative import with no known parent package");
                actual=actual[..dot];
            }
            package=actual;
        }
        if (package.Length==0) throw new PyImportError("attempted relative import with no known parent package");
        if (level<1) throw new PyRuntimeError("invalid relative source level");
        for (long n=1;n<level;n++){
            int dot=package.LastIndexOf('.');
            if(dot<0) throw new PyImportError("attempted relative import beyond top-level package");
            package=package[..dot];
        }
        return raw.Length==0 ? package : package+"."+raw;
    }

    private sealed class HardRelativeOptions {
        internal readonly Dictionary<string,object?[]> Entries = new(StringComparer.Ordinal);
        internal HardRelativeOptions(string wire){
            if(wire.Length==0)return;
            foreach(string row in wire.Split('\n')){
                int split=row.IndexOf('\t');
                if(split<=0 || !Entries.TryAdd(row[..split],split==row.Length-1?Array.Empty<object?>():row[(split+1)..].Split(',')))
                    throw HardNamedUnknown("invalid relative options");
            }
        }
    }
    // 只缓存不能执行代码的字面索引；每次仍验证 Registry 对象、代际和活动父链。
    private static readonly ConditionalWeakTable<string,HardRelativeOptions> RelativeOptions=new();

    // 热目标直接返回，不重跑父导入。冷目标先捕获本层登记，再处理真实父链；父体可能替换本层。
    private static PyModule ImportHardRelativeTarget(string name, Registration chosen, long kind)
    {
        if (PyProvider.Current is not null || !Registry.TryGetValue(name,out var actual)
            || !ReferenceEquals(chosen,actual) || !Stamped(chosen) || chosen.ResourceLocation?.Kind!=kind)
            throw HardNamedUnknown("relative target registration changed");
        if (Cache.TryGetValue(name,out var cached))
            return SameSource(cached,chosen) ? cached : throw HardNamedUnknown("relative cache changed");
        PyModule? parent=null; string? child=null;
        int dot=name.LastIndexOf('.');
        if (dot>=0) {
            string prefix=name[..dot]; child=name[(dot+1)..];
            if (!Registry.TryGetValue(prefix,out var upper) || upper.ResourceLocation is not {IsPackage:true})
                throw HardNamedUnknown("relative parent unavailable");
            parent=ImportHardRelativeTarget(prefix,upper,kind);
            if (PyProvider.Current is not null || !Registry.TryGetValue(name,out actual) || !ReferenceEquals(actual,chosen)
                || !Registry.TryGetValue(prefix,out var after) || !ReferenceEquals(upper,after)
                || !Cache.TryGetValue(prefix,out var active) || !ReferenceEquals(active,parent))
                throw HardNamedUnknown("relative lineage changed during parent initialization");
            if (Cache.TryGetValue(name,out cached)) return SameSource(cached,chosen)?cached:throw HardNamedUnknown("relative child cache changed");
        }
        if (parent is null) RejectImportFinderHooks();
        RequireSourceImportPath(name,parent,child,chosen);
        if (PyProvider.Current is not null || !Registry.TryGetValue(name,out actual) || !ReferenceEquals(chosen,actual))
            throw HardNamedUnknown("relative target changed during path check");
        if (Cache.TryGetValue(name,out cached)) return SameSource(cached,chosen)?cached:throw HardNamedUnknown("relative cache changed in path check");
        var module=InitializeRegisteredModule(name,parent,child,chosen);
        if (!SameSource(module,chosen) || !Registry.TryGetValue(name,out actual) || !ReferenceEquals(chosen,actual))
            throw HardNamedUnknown("relative source changed during import");
        return module;
    }

    /// <summary>通过实际定义单元的静态 getter 读取活 globals，解析并准备同一真实冻结目标。</summary>
    public static object PrepareHardRelativeFromList(string caller,string raw,long level,object?[] keys,string options,PyModuleGet get)
    {
        if (PyProvider.Current is not null || !Registry.TryGetValue(caller,out var registration)
            || !Stamped(registration) || registration.Get!=get)
            throw HardNamedUnknown("relative caller registration or defining globals changed");
        string name=ResolvedHardName(get,raw,level);
        if(!RelativeOptions.GetValue(options,static wire=>new(wire)).Entries.TryGetValue(name,out var absent) || !Registry.TryGetValue(name,out var target) || !Stamped(target))
            throw HardNamedUnknown("relative target outside frozen sources");
        if (!Registry.TryGetValue(caller,out var again) || !ReferenceEquals(again,registration))
            throw HardNamedUnknown("relative caller changed during metadata resolution");
        var module=ImportHardRelativeTarget(name,target,registration.ResourceLocation!.Kind);
        if(target.ResourceLocation is { IsPackage:true }){
            if(PrepareHardNamedFromList(name,keys,absent) is not HardPrepared {Owner:not null} prepared)
                throw HardNamedUnknown("relative package prepare lost target");
            return prepared;
        }
        return new HardPrepared(name,module,keys);
    }
}

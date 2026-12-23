// 已认证普通硬源码的点分别名：先完成真实全名导入，再从实际根按 IMPORT_FROM 逐段读活值。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public static partial class PyModules
{
    // 弱键为当前叶的真实登记；缓存不持有 Python 实例/公开值，也不跨登记代际。
    private sealed class DottedSourceChain
    {
        internal readonly string[] Keys, Names;
        internal readonly Registration[] Origins;
        internal DottedSourceChain(string full)
        {
            Keys=full.Split('.');
            if(Keys.Length<2) throw HardNamedUnknown("dotted alias requires a full source path");
            Names=new string[Keys.Length]; Origins=new Registration[Keys.Length];
            string prefix="";
            for(int i=0;i<Keys.Length;i++)
            {
                string key=Keys[i];
                prefix=i==0 ? key : prefix+"."+key;
                if(key.Length==0 || !Registry.TryGetValue(prefix,out var reg) || !Stamped(reg)
                    || reg.ResourceLocation is not {} loc || (i+1<Keys.Length && !loc.IsPackage)
                    || reg.Package!=(loc.IsPackage ? prefix : i==0 ? "" : Names[i-1])
                    || i>0 && loc.Kind!=Origins[0].ResourceLocation!.Kind)
                    throw HardNamedUnknown("unproved dotted source registration");
                Names[i]=prefix; Origins[i]=reg;
            }
        }
        // 已暖叶不先导父；若接下来需要根对象而根曾失败，会由 Load(0) 真实重试其正文。
        internal PyModule Load(int i)
        {
            string name=Names[i];
            var origin=Origins[i];
            void VerifyOne()
            {
                if(PyProvider.Current is not null || !Registry.TryGetValue(name,out var reg)
                    || !ReferenceEquals(reg,origin) || !Stamped(reg))
                    throw HardNamedUnknown("dotted target changed while preparing parent");
            }
            PyModule? Cached()
            {
                if(!Cache.TryGetValue(name,out var cached))return null;
                if(!SameSource(cached,origin))throw HardNamedUnknown("dotted cache no longer holds its source");
                return cached;
            }
            VerifyOne();
            if(Cached() is {} warm)return warm;
            var parent=i==0 ? null : Load(i-1);
            if(parent is not null && (!Cache.TryGetValue(Names[i-1],out var active) || !ReferenceEquals(parent,active)))
                throw HardNamedUnknown("dotted parent changed before loading its child");
            VerifyOne();
            if(Cached() is {} during)return during;
            if(parent is null)RejectImportFinderHooks();
            string? key=i==0 ? null : Keys[i];
            RequireSourceImportPath(name,parent,key,origin);
            VerifyOne();
            if(parent is not null && (!Cache.TryGetValue(Names[i-1],out var stillParent) || !ReferenceEquals(parent,stillParent)))
                throw HardNamedUnknown("dotted parent changed during path check");
            if(Cached() is {} found)return found;
            return InitializeRegisteredModule(name,parent,key,origin);
        }
        // 实际调用每次重验代际；只要注册被替换，绝不向新对象传递旧凭据。
        internal void Verify()
        {
            if(PyProvider.Current is not null)throw HardNamedUnknown("dotted source provider changed");
            for(int i=0;i<Origins.Length;i++)
            {
                if(!Registry.TryGetValue(Names[i],out var current) || !ReferenceEquals(current,Origins[i]) || !Stamped(current)
                    || Cache.TryGetValue(Names[i],out var module) && !SameSource(module,current))
                    throw HardNamedUnknown("dotted source or cache changed");
            }
        }
    }
    private static readonly ConditionalWeakTable<Registration,DottedSourceChain> DottedChains=new();
    /// <summary>对真实来源的点分有别名导入，依次读取已完成导入的根对象及其中间值。</summary>
    public static object? ImportHardDottedAlias(string full)
    {
        if(PyProvider.Current is not null || !Registry.TryGetValue(full,out var leaf) || !Stamped(leaf))
            throw HardNamedUnknown("dotted source missing its real initializer");
        if(!DottedChains.TryGetValue(leaf,out var chain))
            chain=DottedChains.GetValue(leaf,_=>new DottedSourceChain(full));
        if(chain.Names[^1]!=full)throw HardNamedUnknown("source registered under another path");
        chain.Verify();
        var imported=chain.Load(chain.Names.Length-1);
        chain.Verify();
        var root=chain.Load(0);
        chain.Verify();
        if(!SameSource(imported,leaf) || !SameSource(root,chain.Origins[0]))
            throw HardNamedUnknown("root or leaf changed during import");
        object? value=root;
        for(int i=1;i<chain.Keys.Length;i++)
        {
            var key=chain.Keys[i];
            if(PyProvider.Current is not null || value is IPyForeignObject or PyNativeType
                or PyModule {ForeignObject:not null} or PyClass {ForeignClass:not null}
                or PyInstance {ForeignInstance:not null} or PyBaseException {ForeignObject:not null}
                or PySuper {IsForeignBacked:true})
                throw HardNamedUnknown("foreign intermediate dotted value");
            try{value=PyObject.GetAttr(value,key);continue;}
            catch(PyAttributeError){ }
            // 缺属性时先读取当下对象的公开模块名。只读缓存，不运行 finder、不发布父属性。
            string? name=null;
            try{if(PyStringLayout.TryGet(PyObject.GetAttr(value,"__name__"),out var actual))name=actual;}
            catch(PyBaseException){ }
            if(name is not null)
            {
                string requested=name+"."+key;
                if(Cache.TryGetValue(requested,out var cached))
                {
                    chain.Verify();
                    if(requested!=chain.Names[i] || !SameSource(cached,chain.Origins[i]))
                        throw HardNamedUnknown("fallback outside the actual dotted source chain");
                    value=cached;continue;
                }
            }
            if(value is PyModule module) throw ImportAttributeMissing(module,name??"<unknown module name>",key);
            var error=new PyImportError($"cannot import name '{key}' from '{name??"<unknown module name>"}' (unknown location)");
            if(name is not null)error.UserAttributes["name"]=name;
            throw ImportPathError(error);
        }
        return value;
    }
}

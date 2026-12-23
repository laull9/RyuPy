// 命名语句保留 IMPORT_NAME / IMPORT_FROM 的两个阶段。父读凭据只弱持有值和来源字典。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModuleInstances
{
    private sealed record MixedStep(string Text,bool Parent,bool Star,(string Key,string Alias)[] Names)
    {
        internal bool ModuleObject=>Text.StartsWith('^') || Text.StartsWith('%');
        internal bool RootObject=>Text.StartsWith('^');
        internal bool Copies=>Text.StartsWith('=');
        internal static MixedStep Decode(string text,bool allowCopy=false,bool allowModules=false)
        {
            if(text=="*")return new(text,false,true,[]);
            bool parent=text.StartsWith('@');
            bool copy=allowCopy && text.StartsWith('=');
            bool module=allowModules && (text.StartsWith('^') || text.StartsWith('%'));
            var parts=(parent || copy || module?text[1..]:text).Split('+');
            if(parts.Length>256)throw RefuseStar("oversized fromlist");
            var names=new (string,string)[parts.Length];
            for(int i=0;i<parts.Length;i++)
            {
                string pair=parts[i];int index=pair.IndexOf('~');
                if(index<=0 || index!=pair.LastIndexOf('~'))throw RefuseStar("invalid named slot");
                string key=pair[..index],alias=pair[(index+1)..];
                if(!Valid(key) || !Valid(alias))throw RefuseStar("invalid named key");
                names[i]=(key,alias);
            }
            if(module && names.Length!=1)throw RefuseStar("one binding per ordinary import");
            if(copy && Array.Exists(names,p=>p.Item1!=names[0].Item1))throw RefuseStar("multiple RHS in one value publication");
            return new(text,parent,false,names);
        }
        private static bool Valid(string s)
        {
            if(s.Length==0 || char.IsAsciiDigit(s[0]) || s is "__name__" or "__dict__" or "__package__" or "__file__" or "__cached__" or "__builtins__" or "__loader__" or "__spec__" or "__path__" or "__class__" or "__all__" or "__getattr__" or "__dir__" or "__import__")return false;
            foreach(char c in s)if(!char.IsAsciiLetterOrDigit(c) && c!='_')return false;
            return true;
        }
    }
    private sealed record MixedPublication(WeakReference<object>? Value,PyCompiledModuleCode? Issuer,WeakReference<PyDict>? Source,string? Key)
    {
        internal bool Same(object? v)=>Value is null?v is null:Value.TryGetTarget(out var old)&&ReferenceEquals(old,v);
    }
    private static void NoteMixed(DagActive a,string key,object? value,PyCompiledModuleCode? code,PyDict? source,string? export)
    {
        if(a.Watched?.Contains(key)!=true)return;
        a.Published??=new(StringComparer.Ordinal);
        a.Published[key]=new(value is null?null:new(value),code,source is null?null:new(source),export);
    }
    private static void MixedWrite(DagActive a,PyDict dst,string alias,object? value,PyCompiledModuleCode? code=null,PyDict? source=null,string? name=null)
    {
        if(!dst.TryGet(alias,out var old)||NeedsStarWrite(old,value))dst.Set(alias,value);
        NoteMixed(a,alias,value,code,source,name);
    }
    private static void ReadNamedSource(DagActive a,PyDict dest,PyCompiledModuleCode code,PyModule module,PyDict values,MixedStep step)
    {
        // 非包没有 __path__，CP 的第一阶段直接返回这一个完成的模块；随后逐个读取、立即绑定。
        foreach(var (name,alias) in step.Names)
        {
            if(!values.TryGet(name,out _) && PyModules.TryCached(code.Name+"."+name,out _))
                throw RefuseStar("unproven child cache fallback for ordinary source");
            var value=PyModules.ReadActualFromList(module,values,name);
            MixedWrite(a,dest,alias,value,code,values,name);
        }
    }
    private static void ReadActiveParent(DagActive receiver,PyCompiledModuleCode root,PyDict parent,PyDict dest,MixedStep step)
    {
        var active=receiver.Outer;
        while(active is not null && !ReferenceEquals(active.Context.State.Code,root))active=active.Outer;
        if(active is null || active.Published is null || !active.Cursor.Busy || active.Cursor.Failed ||
           active.Thread!=Environment.CurrentManagedThreadId || !ReferenceEquals(parent,StarGlobals(root,active.Context.State)))
            throw RefuseStar("no active publishing parent");
        // 两次遍历中没有用户 getter 或不安全的旧绑定析构；同一来源只做一次全字典/规格核验，
        // 每个成员每次仍活读，绝不用结构版本或单凭地址证明值相同。
        Dictionary<PyCompiledModuleCode,PyDict>? checkedSources=null;
        object? Live(string key)
        {
            if(!active.Published.TryGetValue(key,out var p) || !parent.TryGet(key,out var current) || !p.Same(current))
                throw RefuseStar("missing or replaced parent publication; child discovery not authorized");
            if(p.Issuer is {} code)
            {
                if(p.Source is null || !p.Source.TryGetTarget(out var issued))throw RefuseStar("stale named issuer");
                checkedSources??=new(ReferenceEqualityComparer.Instance);
                if(!checkedSources.TryGetValue(code,out var live)){live=StarGlobals(code,null);checkedSources.Add(code,live);}
                if(!ReferenceEquals(live,issued) || !live.TryGet(p.Key!,out var src) || !ReferenceEquals(src,current))
                    throw RefuseStar("stale named issuer generation or binding");
            }
            return current;
        }
        // 先从左到右完成整个包 fromlist，不能在第二项验证前写第一项。之后须活读，不缓存 getter 的值。
        foreach(var (key,_) in step.Names)_=Live(key);
        foreach(var (key,alias) in step.Names)MixedWrite(receiver,dest,alias,Live(key));
    }
}

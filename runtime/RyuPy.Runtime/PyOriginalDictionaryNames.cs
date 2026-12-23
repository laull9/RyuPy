// 显式来源试点的冷链接能力：固定实际注册及原键集，不固定可变值，也不运行模块初始化器。
#if RYUPY_NATIVE_ORIGIN
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    private sealed record OriginalDictionary(Dictionary<string,object?> Store, HashSet<string> Keys);
    private static readonly ConditionalWeakTable<Registration,OriginalDictionary> OriginalDictionaries=new();
    private static readonly ConditionalWeakTable<PyModule,Registration> CompletedDictionaries=new();
    private static void NoteOriginalDictionary(string name,Registration registration,Dictionary<string,object?> values)
    {
        if(!(ReferenceEquals(values.Comparer,StringComparer.Ordinal) ||
            ReferenceEquals(values.Comparer,EqualityComparer<string>.Default)))return;
        OriginalDictionaries.Add(registration,new(values,new(values.Keys,StringComparer.Ordinal)));
    }

    // 一个站点的选定键。只有编译器证明站点后方可传入；公开字典的值本身永远不是授权。
    internal interface INativeNames { PyModule Import();object? Read(PyModule module,string key); }
    internal sealed class NativeDictionaryNames : INativeNames
    {
        private readonly string name;
        private readonly Registration registration;
        private readonly OriginalDictionary original;
        private readonly HashSet<string> keys;
        private NativeDictionaryNames(string name,Registration registration,OriginalDictionary original,HashSet<string> keys)
            =>(this.name,this.registration,this.original,this.keys)=(name,registration,original,keys);
        private static bool Ident(string s)
        {
            if(string.IsNullOrEmpty(s)||char.IsAsciiDigit(s[0])||s.StartsWith("__",StringComparison.Ordinal))return false;
            foreach(char c in s)if(!char.IsAsciiLetterOrDigit(c)&&c!='_')return false;
            return true;
        }
        private static PyNotImplementedError Reject()=>new("native named import lacks an exact live dictionary origin");
        private void RegistrationStillOwns()
        {
            if(PyProvider.Current is not null || !Registry.TryGetValue(name,out var reg) || !ReferenceEquals(reg,registration)
                || CandidateCode.ContainsKey(name) || CandidateLocations.ContainsKey(name) || CandidateRoots.Contains(name)
                || ActiveUnavailable.ContainsKey(name) || OutsideSources.Contains(name)
                || original.Store.ContainsKey("__path__") || original.Store.ContainsKey("__getattr__"))throw Reject();
        }
        internal static NativeDictionaryNames Bind(string module,params string[] requested)
            =>BindCore(module,requested,false);
        internal static NativeDictionaryNames BindCore(string module,string[] requested,bool child)=>BindVerified(module,requested,child,false);
        internal static NativeDictionaryNames BindVerified(string module,string[] requested,bool child,bool tree)
        {
            int dot=module.LastIndexOf('.');
            if((child ? dot<=0 || (tree ? !Array.TrueForAll(module[..dot].Split('.'),Ident) || !Registry.TryGetValue(module,out var member) || !RegistryChildren.TryGetValue(member,out _):!Ident(module[..dot])) || !Ident(module[(dot+1)..]):!Ident(module)) || requested.Length==0 || !Registry.TryGetValue(module,out var registration)
                || !registration.NativeRegistration || registration.InstanceCode is not null || registration.ResourceLocation is not null
                || registration.Package!=(dot<0?"":module[..dot]) || registration.File!="" || !OriginalDictionaries.TryGetValue(registration,out var original))
                throw Reject();
            // 原生假包可能不公开 __path__；拒绝它的任何已登记子模块，不冒领包的两阶段 fromlist。
            string prefix=module+".";
            foreach(var key in Registry.Keys)if(key.StartsWith(prefix,StringComparison.Ordinal))throw Reject();
            var keys=new HashSet<string>(StringComparer.Ordinal);
            foreach(var key in requested){
                if(!Ident(key)||!original.Keys.Contains(key))throw Reject();
                keys.Add(key);
            }
            var proof=new NativeDictionaryNames(module,registration,original,keys);
            proof.RegistrationStillOwns();
            if(Cache.TryGetValue(module,out var cached))proof.Confirm(cached);
            return proof;
        }
        private void Confirm(PyModule module)
        {
            RegistrationStillOwns();
            if(!Cache.TryGetValue(name,out var current)||!ReferenceEquals(module,current)||module.State!=2
                || module.ForeignObject is not null||!module.IsNativeRegistration
                || !CompletedDictionaries.TryGetValue(module,out var reg)||!ReferenceEquals(reg,registration)
                || module.DynamicAttributes.Count!=0)throw Reject();
        }
        // 必须在原语句而非冷绑定处执行真正初始化器；失败让普通注册的事务清除缓存并原样传播。
        PyModule INativeNames.Import()=>Import();object? INativeNames.Read(PyModule module,string key)=>Read(module,key);
        internal PyModule Import()
        {
            if(name.Contains('.'))throw Reject(); // 子项必须经原目录，不得绕开父缓存。
            RegistrationStillOwns();
            var m=Cache.TryGetValue(name,out var warm)?warm:InitializeRegisteredModule(name,null,null,registration);
            Confirm(m);return m;
        }
        internal object? Read(PyModule module,string key)
        {
            Confirm(module);
            if(!keys.Contains(key))throw Reject();
            // 公开值有意不快照；即使刚被改成 None 也按原始字典读取。
            if(original.Store.TryGetValue(key,out var value))return value;
            // 未证明文件位置、同名缓存子项与 from-import 诊断时，绝不伪造 Python 错误。
            throw Reject();
        }
    }
}
#endif

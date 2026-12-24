// Test-only actual compiled managed metadata inspection. All references are structural
// direct call/field observations, NOT complete runtime/virtual/callback reachability.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using System.Security.Cryptography;
using System.Text.Json;
using RyuPy.Runtime;

static class Program {
    sealed record Site(int CallerToken,string Caller,int Offset,string Opcode,int TargetToken,string Target,string[] LocalWindow);
    sealed record FieldSite(int CallerToken,string Caller,int Offset,string Opcode,string Field);
    sealed record Failure(string Caller,int Offset,string Reason);
    static readonly Dictionary<short,OpCode> Opcodes=typeof(OpCodes).GetFields(BindingFlags.Public|BindingFlags.Static)
        .Where(x=>x.FieldType==typeof(OpCode)).Select(x=>(OpCode)x.GetValue(null)!).ToDictionary(x=>x.Value);
    static string Name(MethodBase m)=>m.DeclaringType!.FullName+"::"+m.Name;
    static int I32(byte[] b,int i)=>BitConverter.ToInt32(b,i);
    static int OperandLength(OperandType t,byte[] b,int i)=>t switch {
        OperandType.InlineNone=>0,
        OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar=>1,
        OperandType.InlineVar=>2,
        OperandType.InlineBrTarget or OperandType.InlineField or OperandType.InlineI or OperandType.InlineMethod or OperandType.InlineSig or OperandType.InlineString or OperandType.InlineTok or OperandType.InlineType or OperandType.ShortInlineR=>4,
        OperandType.InlineI8 or OperandType.InlineR=>8,
        OperandType.InlineSwitch=>checked(4+4*I32(b,i)),
        _=>throw new InvalidDataException("unexpected actual operand "+t)
    };
    static void Write<T>(string root,string file,T value)=>File.WriteAllText(Path.Combine(root,file),JsonSerializer.Serialize(value,new JsonSerializerOptions{WriteIndented=true}));
    static void Main(string[] args){
        var asm=typeof(PyModules).Assembly;var module=typeof(PyModules).Module;
        string root=args.Single();Directory.CreateDirectory(root);
        var methods=new Dictionary<int,MethodBase>();
        const BindingFlags all=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance|BindingFlags.DeclaredOnly;
        foreach(Type t in asm.GetTypes()){
            foreach(var m in t.GetMethods(all).Cast<MethodBase>().Concat(t.GetConstructors(all))){if(m.Module==module)methods[m.MetadataToken]=m;}
            if(t.TypeInitializer is {} cc && cc.Module==module)methods[cc.MetadataToken]=cc;
        }
        var sites=new List<Site>();var fields=new List<FieldSite>();var failures=new List<Failure>();
        var direct=new Dictionary<int,HashSet<int>>();int bodies=0,external=0,virtualCalls=0,indirect=0,noBody=0;
        foreach(var (token,m) in methods.OrderBy(x=>x.Key)){
            byte[]? code;
            try{code=m.GetMethodBody()?.GetILAsByteArray();}
            catch(Exception e){failures.Add(new(Name(m),-1,e.GetType().Name));continue;}
            if(code is null){noBody++;continue;}bodies++;
            var ta=m.DeclaringType!.IsGenericType?m.DeclaringType.GetGenericArguments():Type.EmptyTypes;
            var ma=m.IsGenericMethod?m.GetGenericArguments():Type.EmptyTypes;
            var window=new Queue<string>();
            for(int pos=0;pos<code.Length;){
                int off=pos;short opval=code[pos++];
                if(opval==0xfe)opval=unchecked((short)(0xfe00|code[pos++]));
                if(!Opcodes.TryGetValue(opval,out var op))throw new InvalidDataException("unrecognized actual opcode");
                int arg=pos;int len=OperandLength(op.OperandType,code,pos);pos=checked(pos+len);
                if(pos>code.Length)throw new InvalidDataException("invalid actual IL operand");
                string item=off.ToString("x4")+":"+op.Name;
                if(op.OperandType==OperandType.InlineString){
                    item+=" "+module.ResolveString(I32(code,arg));
                }
                if(op.OperandType==OperandType.InlineMethod){
                    try{
                        var target=module.ResolveMethod(I32(code,arg),ta,ma)??throw new InvalidDataException("null actual MethodBase");
                        item+=" "+Name(target);
                        if(op==OpCodes.Callvirt||op==OpCodes.Ldvirtftn)virtualCalls++;
                        if(target.Module==module && (op==OpCodes.Call||op==OpCodes.Newobj||op==OpCodes.Ldftn)){
                            if(!direct.TryGetValue(token,out var set))direct[token]=set=new();
                            set.Add(target.MetadataToken);
                        }else if(target.Module!=module)external++;
                        string owner=target.DeclaringType!.FullName??"";
                        bool watched=target.DeclaringType==typeof(PyModules)&&
                            (target.Name.Contains("Register",StringComparison.Ordinal)||target.Name.Contains("Import",StringComparison.Ordinal)||
                             target.Name.Contains("Cache",StringComparison.Ordinal)||target.Name.Contains("Candidate",StringComparison.Ordinal)||
                             target.Name.Contains("Unavailable",StringComparison.Ordinal)||target.Name.Contains("Find",StringComparison.Ordinal)||
                             target.Name.Contains("Alias",StringComparison.Ordinal)) ||
                             target.DeclaringType==typeof(PyProvider);
                        if(watched)sites.Add(new(token,Name(m),off,op.Name!,target.MetadataToken,owner+"::"+target.Name,window.ToArray()));
                    }catch(Exception e){failures.Add(new(Name(m),off,e.GetType().Name+":"+e.Message));}
                }
                if(op==OpCodes.Calli)indirect++;
                if(op.OperandType==OperandType.InlineField){
                    try{
                        var fld=module.ResolveField(I32(code,arg),ta,ma)??throw new InvalidDataException("null actual field");
                        item+=" "+fld.DeclaringType!.FullName+"::"+fld.Name;
                        if(fld.DeclaringType==typeof(PyModules) || fld.DeclaringType==typeof(PyProvider))
                            fields.Add(new(token,Name(m),off,op.Name!,fld.Name));
                    }catch(Exception e){failures.Add(new(Name(m),off,e.GetType().Name+":"+e.Message));}
                }
                window.Enqueue(item.Length>800?item[..800]:item);
                if(window.Count>16)window.Dequeue();
            }
        }
        var roots=methods.Where(x=>x.Value.DeclaringType==typeof(PySystem)&&x.Value.Name is "InitializeCompiledBase" or "InitializeClosedNativeCore" or "Initialize" ||
             x.Value.DeclaringType==typeof(PyNativeModules)&&x.Value.Name is "RegisterBase" or "RegisterPrefix" or "RegisterSuffix" or "RegisterCore" or "RegisterMath").ToArray();
        var reach=new Dictionary<string,object>();
        foreach(var (token,m) in roots){
            var seen=new HashSet<int>();var todo=new Stack<int>();todo.Push(token);
            while(todo.Count!=0){int current=todo.Pop();if(!seen.Add(current))continue;if(direct.TryGetValue(current,out var set))foreach(int next in set)todo.Push(next);}
            var rs=sites.Where(x=>seen.Contains(x.CallerToken)).ToArray();
            reach[Name(m)]=new{direct_referenced_methods=seen.Count,watched_sites=rs.Length,watched=rs.Select(x=>new{x.Caller,x.Offset,x.Opcode,x.Target}).ToArray()};
        }
        string sha=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(asm.Location))).ToLowerInvariant();
        var registryWrites=fields.Where(x=>x.Field=="Registry"||x.Field=="Cache"||x.Field=="CacheAliasNames"||x.Field.StartsWith("Candidate",StringComparison.Ordinal)||x.Field=="ActiveUnavailable").ToArray();
        var summary=new{compiled_sha256=sha,methods=methods.Count,bodies,noBody,external,virtualCalls,indirect,resolution_failures=failures.Count,actual_watch_sites=sites.Count,registry_field_refs=registryWrites.Length,static_reference_only=true,complete=false};
        Write(root,"summary.json",summary);Write(root,"module-sites.json",sites);Write(root,"registry-fields.json",registryWrites);Write(root,"resolution-failures.json",failures);Write(root,"direct-lower-bound.json",reach);
        Console.WriteLine("IL_ACTUAL_CENSUS "+JsonSerializer.Serialize(summary));
        foreach(var s in sites.Where(x=>x.Target.Contains("::RegisterNative",StringComparison.Ordinal)||x.Target.EndsWith("::Register",StringComparison.Ordinal)||x.Target.Contains("::AddCacheAlias",StringComparison.Ordinal)))
            Console.WriteLine("IL_REGISTRATION_SITE "+JsonSerializer.Serialize(s));
        foreach(var x in registryWrites.Select(x=>new{x.Caller,x.Field}).Distinct())Console.WriteLine("IL_REGISTRY_FIELD_OWNER "+JsonSerializer.Serialize(x));
        if(!sites.Any(x=>x.Caller.EndsWith("PyNativeModules::RegisterPrefix")&&x.Target.EndsWith("PyModules::RegisterNative")) ||
           !sites.Any(x=>x.Caller.EndsWith("PyModules::RegisterNative")&&x.Target.EndsWith("PyModules::RegisterNativeLazy")) ||
           !sites.Any(x=>x.Caller.EndsWith("PyModules::ImportAttr")&&x.Target.EndsWith("PyModules::Import")))
            throw new Exception("missing expected actual metadata witnesses");
    }
}

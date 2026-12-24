// Test-only exact native registration literal-name proof from actual compiled CLR IL.
// No user source or arbitrary runtime authority. Unknown/non-direct registration refs,
// unsupported IL, unresolved tokens or unreachable registration callsites fail.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using System.Security.Cryptography;
using System.Text.Json;
using RyuPy.Runtime;
static class Program {
    readonly record struct Symbol(string? Literal,int Arg,int Fresh=-1) {
        public static readonly Symbol Unknown=new(null,-1);
        public static Symbol Text(string s)=>new(s,-1);
        public static Symbol Formal(int i)=>new(null,i);
        public static Symbol Allocation(int i)=>new(null,-1,i);
    }
    sealed record Ins(int Offset,int Next,OpCode Op,int Operand,int[] Targets,MethodBase? Method,string? Text,FieldInfo? Field);
    sealed record Site(string Caller,int CallerToken,int Offset,string Target,string? Literal,int ForwardArg);
    sealed class State {
        internal readonly List<Symbol> Stack=new();
        internal readonly Symbol[] Locals;
        internal readonly Symbol[] Args;
        internal readonly Dictionary<(int Allocation,int Field),Symbol> Captures=new();
        internal State(int locals,int args){Locals=Enumerable.Repeat(Symbol.Unknown,locals).ToArray();Args=Enumerable.Range(0,args).Select(Symbol.Formal).ToArray();}
        internal State Clone(){var x=new State(Locals.Length,Args.Length);Locals.CopyTo(x.Locals,0);Args.CopyTo(x.Args,0);x.Stack.AddRange(Stack);foreach(var pair in Captures)x.Captures.Add(pair.Key,pair.Value);return x;}
        internal void KillAll(){Array.Fill(Locals,Symbol.Unknown);Array.Fill(Args,Symbol.Unknown);Captures.Clear();}
    }
    static readonly Dictionary<short,OpCode> Opcodes=typeof(OpCodes).GetFields(BindingFlags.Public|BindingFlags.Static).Where(x=>x.FieldType==typeof(OpCode)).Select(x=>(OpCode)x.GetValue(null)!).ToDictionary(x=>x.Value);
    static string Name(MethodBase m)=>m.DeclaringType!.FullName+"::"+m.Name;
    static bool IsRegistrar(MethodBase? m)=>m?.DeclaringType==typeof(PyModules)&&m.Name is "RegisterNative" or "RegisterNativeLazy";
    static int I32(byte[] b,int i)=>BitConverter.ToInt32(b,i);
    static int Len(OperandType t,byte[] b,int i)=>t switch {
        OperandType.InlineNone=>0,OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar=>1,
        OperandType.InlineVar=>2,
        OperandType.InlineBrTarget or OperandType.InlineField or OperandType.InlineI or OperandType.InlineMethod or OperandType.InlineSig or OperandType.InlineString or OperandType.InlineTok or OperandType.InlineType or OperandType.ShortInlineR=>4,
        OperandType.InlineI8 or OperandType.InlineR=>8,OperandType.InlineSwitch=>checked(4+4*I32(b,i)),
        _=>throw new InvalidDataException("unknown operand "+t)
    };
    static List<Ins> Decode(MethodBase m,byte[] code){
        var result=new List<Ins>();var module=m.Module;
        var ta=m.DeclaringType!.IsGenericType?m.DeclaringType.GetGenericArguments():Type.EmptyTypes;var ma=m.IsGenericMethod?m.GetGenericArguments():Type.EmptyTypes;
        for(int i=0;i<code.Length;){
            int off=i;short n=code[i++];if(n==0xfe)n=unchecked((short)(0xfe00|code[i++]));
            var op=Opcodes[n];int at=i;int len=Len(op.OperandType,code,at);i=checked(i+len);if(i>code.Length)throw new InvalidDataException("bad IL");
            int v=len switch{1=>code[at],2=>BitConverter.ToUInt16(code,at),4=>I32(code,at),_=>0};
            var targets=op.OperandType switch{
                OperandType.ShortInlineBrTarget=>new[]{i+unchecked((sbyte)code[at])},OperandType.InlineBrTarget=>new[]{i+v},
                OperandType.InlineSwitch=>Enumerable.Range(0,I32(code,at)).Select(j=>i+I32(code,at+4+j*4)).ToArray(),_=>Array.Empty<int>()
            };
            MethodBase? tgt=null;string? text=null;FieldInfo? field=null;
            if(op.OperandType==OperandType.InlineMethod)tgt=module.ResolveMethod(v,ta,ma)??throw new InvalidDataException("null method token");
            if(op.OperandType==OperandType.InlineTok)tgt=module.ResolveMember(v,ta,ma) as MethodBase;
            if(op.OperandType==OperandType.InlineString)text=module.ResolveString(v);
            if(op.OperandType==OperandType.InlineField)field=module.ResolveField(v,ta,ma)??throw new InvalidDataException("null field token");
            result.Add(new(off,i,op,v,targets,tgt,text,field));
        }
        return result;
    }
    static int Var(Ins i,string prefix){
        var n=i.Op.Name!;
        if(n==prefix+".0")return 0;if(n==prefix+".1")return 1;if(n==prefix+".2")return 2;if(n==prefix+".3")return 3;
        if(n==prefix||n==prefix+".s")return i.Operand;return -1;
    }
    static void Pop(State s,int n){if(n<0||n>s.Stack.Count)throw new InvalidDataException("bad stack pop");s.Stack.RemoveRange(s.Stack.Count-n,n);}
    static Symbol Take(State s){if(s.Stack.Count==0)throw new InvalidDataException("empty stack");var x=s.Stack[^1];Pop(s,1);return x;}
    static int Fixed(StackBehaviour b,string prefix){
        var n=b.ToString();if(n==prefix+"0")return 0;
        var parts=n.Split('_');if(parts.All(x=>x.StartsWith(prefix,StringComparison.OrdinalIgnoreCase)))return parts.Length;
        throw new InvalidDataException("unsupported variable stack effect "+n);
    }
    static Symbol Join(Symbol a,Symbol b)=>a==b?a:Symbol.Unknown;
    static bool Merge(State old,State x){
        if(old.Stack.Count!=x.Stack.Count||old.Args.Length!=x.Args.Length||old.Locals.Length!=x.Locals.Length)throw new InvalidDataException("inconsistent stack join");
        bool changed=false;for(int j=0;j<old.Stack.Count;j++){var v=Join(old.Stack[j],x.Stack[j]);if(v!=old.Stack[j]){changed=true;old.Stack[j]=v;}}
        for(int j=0;j<old.Locals.Length;j++){var v=Join(old.Locals[j],x.Locals[j]);if(v!=old.Locals[j]){changed=true;old.Locals[j]=v;}}
        for(int j=0;j<old.Args.Length;j++){var v=Join(old.Args[j],x.Args[j]);if(v!=old.Args[j]){changed=true;old.Args[j]=v;}}
        foreach(var key in old.Captures.Keys.ToArray())if(!x.Captures.TryGetValue(key,out var value)||old.Captures[key]!=value){old.Captures.Remove(key);changed=true;}
        return changed;
    }
    static bool TrivialCompilerCapture(MethodBase ctor,MethodBase owner){
        if(ctor.DeclaringType?.DeclaringType!=owner.DeclaringType||ctor.DeclaringType?.IsDefined(typeof(System.Runtime.CompilerServices.CompilerGeneratedAttribute),false)!=true||ctor.GetParameters().Length!=0||ctor.GetMethodBody()?.GetILAsByteArray() is not {} bytes)return false;
        var il=Decode(ctor,bytes).Where(x=>x.Op!=OpCodes.Nop).ToArray();
        return il.Length==3&&il[0].Op==OpCodes.Ldarg_0&&il[1].Op==OpCodes.Call&&il[1].Method?.DeclaringType==typeof(object)&&il[1].Method is ConstructorInfo&&il[2].Op==OpCodes.Ret;
    }
    static List<Site> Prove(MethodBase owner,MethodBody body,List<Ins> code){
        var offsets=code.ToDictionary(x=>x.Offset);
        // Restrict heap facts to the actual acyclic compiler-generated forwarding closure.
        bool forwarder=owner.DeclaringType==typeof(PyModules)&&owner.Name=="RegisterNative"&&code.All(i=>i.Targets.All(t=>t>i.Offset));
        if(forwarder)foreach(var i in code)Console.WriteLine($"ACTUAL_FORWARDER_IL {i.Offset} {i.Op.Name} {i.Method?.DeclaringType}::{i.Method?.Name} {i.Field?.DeclaringType}::{i.Field?.Name}");
        var addressLocals=code.Select(i=>Var(i,"ldloca")).Where(i=>i>=0).ToHashSet();
        var addressArgs=code.Select(i=>Var(i,"ldarga")).Where(i=>i>=0).ToHashSet();
        var incoming=new Dictionary<int,State>();var work=new Queue<int>();
        var accepted=new Dictionary<int,Symbol>();
        int argc=owner.GetParameters().Length+(owner.IsStatic?0:1);
        var first=new State(body.LocalVariables.Count,argc);
        foreach(int a in addressArgs)first.Args[a]=Symbol.Unknown;
        incoming.Add(0,first);work.Enqueue(0);int budget=0;
        void Edge(int off,State s){
            if(!offsets.ContainsKey(off))throw new InvalidDataException("bad IL branch offset");
            if(incoming.TryGetValue(off,out var previous)){if(Merge(previous,s))work.Enqueue(off);}
            else{incoming.Add(off,s.Clone());work.Enqueue(off);}
        }
        while(work.Count!=0){
            if(++budget>code.Count*512+1024)throw new InvalidDataException("IL flow budget");
            int off=work.Dequeue();var ins=offsets[off];var st=incoming[off].Clone();
            // Every protected instruction may transfer before or after its
            // effects. Kill all local/argument facts conservatively in handlers.
            foreach(var clause in body.ExceptionHandlingClauses){
                if(off<clause.TryOffset||off>=clause.TryOffset+clause.TryLength)continue;
                var eh=st.Clone();eh.KillAll();eh.Stack.Clear();
                if(clause.Flags==ExceptionHandlingClauseOptions.Clause||clause.Flags==ExceptionHandlingClauseOptions.Filter)eh.Stack.Add(Symbol.Unknown);
                if(clause.Flags==ExceptionHandlingClauseOptions.Filter)Edge(clause.FilterOffset,eh);
                Edge(clause.HandlerOffset,eh);
            }
            var op=ins.Op;bool terminal=false;
            int l=Var(ins,"ldloc"),sl=Var(ins,"stloc"),a=Var(ins,"ldarg"),sa=Var(ins,"starg");
            if(l>=0)st.Stack.Add(addressLocals.Contains(l)?Symbol.Unknown:st.Locals[l]);
            else if(sl>=0)st.Locals[sl]=addressLocals.Contains(sl)?(Take(st),Symbol.Unknown).Item2:Take(st);
            else if(a>=0)st.Stack.Add(addressArgs.Contains(a)?Symbol.Unknown:st.Args[a]);
            else if(sa>=0)st.Args[sa]=addressArgs.Contains(sa)?(Take(st),Symbol.Unknown).Item2:Take(st);
            else if(op==OpCodes.Ldstr)st.Stack.Add(Symbol.Text(ins.Text!));
            else if(op==OpCodes.Dup){if(st.Stack.Count==0)throw new InvalidDataException("dup empty");st.Stack.Add(st.Stack[^1]);}
            else if(op==OpCodes.Stfld&&forwarder&&ins.Field is {} sf){
                var v=Take(st);var obj=Take(st);
                if(obj.Fresh>=0&&!sf.IsStatic){var alloc=offsets[obj.Fresh];if(alloc.Method?.DeclaringType!=sf.DeclaringType)st.Captures.Clear();else if(sf.FieldType==typeof(string))st.Captures[(obj.Fresh,sf.MetadataToken)]=v;}else st.Captures.Clear();
            }
            else if(op==OpCodes.Ldfld&&forwarder&&ins.Field is {} lf){
                var obj=Take(st);st.Stack.Add(obj.Fresh>=0&&st.Captures.TryGetValue((obj.Fresh,lf.MetadataToken),out var v)?v:Symbol.Unknown);
            }
            else if(op==OpCodes.Call||op==OpCodes.Callvirt||op==OpCodes.Newobj){
                var callee=ins.Method??throw new InvalidDataException("call token missing");
                int pop=callee.GetParameters().Length+(op==OpCodes.Newobj||callee.IsStatic?0:1);
                if(pop>st.Stack.Count)throw new InvalidDataException("bad call stack");
                if(IsRegistrar(callee)){
                    if(op!=OpCodes.Call||!callee.IsStatic||pop==0)throw new InvalidDataException("non-direct registrar call");
                    Symbol value=st.Stack[st.Stack.Count-pop];
                    accepted[off]=accepted.TryGetValue(off,out var old)?Join(old,value):value;
                }
                Pop(st,pop);
                // No heap fact survives a call or escaped fnptr. The forwarded string on the evaluation stack is an immutable value.
                st.Captures.Clear();
                if(op==OpCodes.Newobj&&forwarder&&TrivialCompilerCapture(callee,owner))st.Stack.Add(Symbol.Allocation(off));
                else if(op==OpCodes.Newobj||callee is MethodInfo mi&&mi.ReturnType!=typeof(void))st.Stack.Add(Symbol.Unknown);
            }
            else if(op==OpCodes.Ret){
                if(owner is MethodInfo ret&&ret.ReturnType!=typeof(void))Pop(st,1);
                if(st.Stack.Count!=0)throw new InvalidDataException("nonempty return stack");
                terminal=true;
            }
            else if(op==OpCodes.Leave||op==OpCodes.Leave_S){
                // Do not carry literal facts across unknown finally effects.
                st.Stack.Clear();st.KillAll();foreach(int t in ins.Targets)Edge(t,st);terminal=true;
            }
            else if(op==OpCodes.Endfinally||op==OpCodes.Endfilter||op==OpCodes.Throw||op==OpCodes.Rethrow){terminal=true;}
            else if(op==OpCodes.Calli||op==OpCodes.Jmp){throw new InvalidDataException("indirect or jump in native registrar caller");}
            else{
                if(op==OpCodes.Ldflda||op==OpCodes.Stsfld||op==OpCodes.Stobj||op.Name!.StartsWith("stind",StringComparison.Ordinal))st.Captures.Clear();
                Pop(st,Fixed(op.StackBehaviourPop,"Pop"));
                int n=Fixed(op.StackBehaviourPush,"Push");for(int k=0;k<n;k++)st.Stack.Add(Symbol.Unknown);
            }
            if(terminal)continue;
            if(op.FlowControl==FlowControl.Branch){foreach(int t in ins.Targets)Edge(t,st);}
            else if(op.FlowControl==FlowControl.Cond_Branch){foreach(int t in ins.Targets)Edge(t,st);if(offsets.ContainsKey(ins.Next))Edge(ins.Next,st);}
            else if(op.FlowControl is not (FlowControl.Return or FlowControl.Throw)){if(offsets.ContainsKey(ins.Next))Edge(ins.Next,st);}
        }
        var rows=new List<Site>();
        foreach(var i in code.Where(x=>IsRegistrar(x.Method))){
            if(!accepted.TryGetValue(i.Offset,out var a))throw new InvalidDataException("unproved/unreachable registration site");
            bool forward=owner.DeclaringType==typeof(PyModules)&&owner.Name=="RegisterNative"&&i.Method!.Name=="RegisterNativeLazy"&&a.Arg==0;
            if(a.Literal is null&&!forward)throw new InvalidDataException("dynamic native name "+Name(owner)+":"+i.Offset);
            rows.Add(new(Name(owner),owner.MetadataToken,i.Offset,Name(i.Method!),a.Literal,forward?0:-1));
        }
        return rows;
    }
        // Direct + function-pointer + static-initializer edges over *all* actual compiled
    // own bodies. Virtual/interface/callback/external dispatch remains unresolved;
    // these paths are only witnesses, not a complete authority certificate.
    static void CapabilityReach(Dictionary<int,MethodBase> all,Module module,string dest){
        var edges=new Dictionary<int,HashSet<int>>();
        var dynamicSinks=new Dictionary<int,string[]>();
        var unknownEdges=new Dictionary<int,int>();
        int allBodies=0, allResolved=0;
        foreach(var m in all.Values){
            var set=new HashSet<int>();edges[m.MetadataToken]=set;
            var hazards=new SortedSet<string>(StringComparer.Ordinal);
            var body=m.GetMethodBody();if(body?.GetILAsByteArray() is not {} bytes)continue;
            allBodies++;
            int indirect=0;
            foreach(var ins in Decode(m,bytes)){
                if(ins.Method is {} target){
                    bool call=ins.Op==OpCodes.Call||ins.Op==OpCodes.Callvirt||ins.Op==OpCodes.Newobj;
                    bool pointer=ins.Op==OpCodes.Ldftn||ins.Op==OpCodes.Ldvirtftn||ins.Op==OpCodes.Ldtoken;
                    if(call||pointer){
                        allResolved++;
                        if(target.Module==module&&all.ContainsKey(target.MetadataToken))set.Add(target.MetadataToken);
                        else indirect++;
                        if(ins.Op==OpCodes.Ldvirtftn||ins.Op==OpCodes.Callvirt&&target is MethodInfo mi&&mi.IsVirtual&&!mi.IsFinal&&mi.DeclaringType?.IsSealed!=true)indirect++;
                        if((target.IsStatic||ins.Op==OpCodes.Newobj)&&target.DeclaringType?.TypeInitializer is {} init&&init.Module==module&&all.ContainsKey(init.MetadataToken))set.Add(init.MetadataToken);
                        string n=Name(target);
                        if(target.DeclaringType==typeof(PyModules)&&target.Name is ("Import" or "ImportAttr" or "ImportStar" or "AddCacheAlias" or "RegisterNative" or "RegisterNativeLazy" or "Register" or "FindSpec" or "TryCached" or "CacheSnapshot"))
                            hazards.Add(n);
                        if(target.DeclaringType?.FullName?.StartsWith("RyuPy.Runtime.PyProvider",StringComparison.Ordinal)==true)hazards.Add(n);
                        if(target.DeclaringType?.FullName?.StartsWith("System.Reflection.",StringComparison.Ordinal)==true&&target.Name is ("Invoke" or "InvokeMember" or "Load" or "CreateInstance")||
                            target.DeclaringType==typeof(Type)&&target.Name is ("GetType" or "GetMethod" or "InvokeMember")||
                            target.DeclaringType==typeof(System.Runtime.InteropServices.NativeLibrary)&&target.Name is ("Load" or "TryLoad" or "GetExport")||
                            target.DeclaringType==typeof(Delegate)&&target.Name=="DynamicInvoke")hazards.Add(n);
                    }
                }
                if(ins.Op==OpCodes.Calli||ins.Op==OpCodes.Jmp)indirect++;
                if(ins.Field is {} field){
                    if(field.IsStatic&&field.DeclaringType?.TypeInitializer is {} init&&init.Module==module&&all.ContainsKey(init.MetadataToken))set.Add(init.MetadataToken);
                    if(field.DeclaringType==typeof(PyModules)&&field.Name is ("Registry" or "Cache" or "CacheAliasNames" or "CandidateCode" or "CandidateRoots" or "ActiveUnavailable"))hazards.Add("field:"+field.Name);
                }
            }
            if(hazards.Count!=0)dynamicSinks[m.MetadataToken]=hazards.ToArray();
            if(indirect!=0)unknownEdges[m.MetadataToken]=indirect;
        }
        var roots=all.Values.Where(m=>m.DeclaringType?.FullName=="RyuPy.Runtime.PyNativeModules"&&m.Name.StartsWith("RegisterClosedPlan",StringComparison.Ordinal)
            ||m.DeclaringType?.FullName=="RyuPy.Runtime.PyModuleBuiltins"&&m.Name=="Create"
            ||m.DeclaringType?.FullName=="RyuPy.Runtime.PySystem"&&m.Name=="InitializeStateCore").OrderBy(Name).ToArray();
        if(roots.Length!=13)throw new InvalidDataException("actual grouped root inventory changed "+roots.Length);
        var rows=new List<object>();
        foreach(var root in roots){
            var prev=new Dictionary<int,int>{{root.MetadataToken,-1}};var queue=new Queue<int>();queue.Enqueue(root.MetadataToken);
            while(queue.Count!=0){var x=queue.Dequeue();foreach(int y in edges[x])if(prev.TryAdd(y,x))queue.Enqueue(y);}
            var witnesses=new SortedDictionary<string,string[]>(StringComparer.Ordinal);
            var directImportCallers=new SortedSet<string>(StringComparer.Ordinal);
            foreach(int t in prev.Keys.Where(dynamicSinks.ContainsKey)){
                var path=new List<string>();for(int x=t;x>=0;x=prev[x])path.Add(Name(all[x]));path.Reverse();
                foreach(string hazard in dynamicSinks[t]){if(!witnesses.TryGetValue(hazard,out var p)||path.Count<p.Length)witnesses[hazard]=path.ToArray();}
                if(dynamicSinks[t].Any(x=>x is "RyuPy.Runtime.PyModules::Import" or "RyuPy.Runtime.PyModules::ImportAttr" or "RyuPy.Runtime.PyModules::AddCacheAlias"))
                    directImportCallers.Add(Name(all[t]));
            }
            var row=new{root=Name(root),reachable=prev.Count,unresolved_call_edges=prev.Keys.Where(unknownEdges.ContainsKey).Sum(t=>unknownEdges[t]),direct_import_callers=directImportCallers,witnesses,authority_proven=false};
            rows.Add(row);Console.WriteLine("ACTUAL_GROUP_EFFECT_REACH "+JsonSerializer.Serialize(row));
        }
        File.WriteAllText(Path.Combine(dest,"native-effect-reach.json"),JsonSerializer.Serialize(new{methods=all.Count,bodies=allBodies,direct_and_pointer_or_external_edges=allResolved,watched_method_sites=dynamicSinks.Count,roots=rows,complete=false},new JsonSerializerOptions{WriteIndented=true}));
    }
static void Main(string[] args){
        var asm=typeof(PyModules).Assembly;var module=typeof(PyModules).Module;var all=new Dictionary<int,MethodBase>();
        const BindingFlags flags=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance|BindingFlags.DeclaredOnly;
        foreach(Type t in asm.GetTypes()){
            foreach(var m in t.GetMethods(flags).Cast<MethodBase>().Concat(t.GetConstructors(flags)))if(m.Module==module)all[m.MetadataToken]=m;
            if(t.TypeInitializer is {} c&&c.Module==module)all[c.MetadataToken]=c;
        }
        CapabilityReach(all,module,args.Single());
        var rows=new List<Site>();int bodies=0,callers=0;var reflective=new SortedSet<string>(StringComparer.Ordinal);
        foreach(var m in all.Values){
            var body=m.GetMethodBody();if(body?.GetILAsByteArray() is not {} bytes)continue;bodies++;
            var code=Decode(m,bytes);
            foreach(var i in code){
                if(i.Method is {} target && (target.DeclaringType?.FullName?.StartsWith("System.Reflection.",StringComparison.Ordinal)==true && target.Name.Contains("Invoke",StringComparison.Ordinal)
                    ||target.DeclaringType==typeof(Delegate)&&target.Name.Contains("Invoke",StringComparison.Ordinal)
                    ||target.DeclaringType==typeof(Type)&&target.Name.StartsWith("GetMethod",StringComparison.Ordinal)))
                    reflective.Add(Name(m)+" -> "+Name(target));
            }
            if(!code.Any(i=>IsRegistrar(i.Method)))continue;
            callers++;
            if(code.Any(i=>IsRegistrar(i.Method)&&i.Op!=OpCodes.Call))throw new InvalidDataException("non-call registration reference");
            rows.AddRange(Prove(m,body,code));
        }
        var names=rows.Where(x=>x.Literal is not null).Select(x=>x.Literal!).Distinct(StringComparer.Ordinal).OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        if(rows.Count!=71||callers!=22||rows.Count(x=>x.ForwardArg==0)!=1||!names.SequenceEqual(new string[]{"__future__","_thread","argparse","atexit","base64","binascii","bisect","builtins","codecs","collections","collections.abc","contextlib","copy","dataclasses","datetime","decimal","enum","errno","functools","getopt","gettext","gzip","hashlib","hmac","html","http","http.client","importlib","importlib.machinery","importlib.metadata","importlib.resources","importlib.util","inspect","io","itertools","json","logging","math","operator","optparse","os","os.path","pathlib","random","re","shutil","sqlite3","ssl","stat","string","sys","textwrap","threading","time","traceback","types","typing","unicodedata","unittest","urllib","urllib.error","urllib.parse","urllib.request","warnings","weakref","xml","xml.etree","xml.etree.ElementTree","zipfile","zlib"})||all.Count<8936||bodies<8795)throw new InvalidDataException("actual registry census does not match independent CLR witness");
        // Separate actual fresh base observer from direct registration supersets.
        PySystem.InitializeCompiledBase("literal-registry-census.py",[]);
        var registry=(IDictionary)typeof(PyModules).GetField("Registry",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
        var actual=registry.Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        if(actual.Length!=68||!actual.SequenceEqual(names.Where(n=>n is not ("inspect" or "gettext"))))throw new InvalidDataException("actual base census differs");
        string sha=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(asm.Location))).ToLowerInvariant();
        var result=new{sha,methods=all.Count,bodies,callers,sites=rows.Count,literal_names=names,actual_base=actual,forwarded=rows.Count(x=>x.ForwardArg==0),reflective_references=reflective,source_authority_proven=false,rows};
        File.WriteAllText(Path.Combine(args.Single(),"literal-registry.json"),JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine("ACTUAL_LITERAL_REGISTRY "+JsonSerializer.Serialize(new{sha,methods=all.Count,bodies,callers,sites=rows.Count,literal_names=names,actual_base=actual,reflective_references=reflective,source_authority_proven=false}));
        foreach(var r in rows.OrderBy(x=>x.Caller).ThenBy(x=>x.Offset))Console.WriteLine("ACTUAL_REGISTRAR_ARG "+JsonSerializer.Serialize(r));
    }
}

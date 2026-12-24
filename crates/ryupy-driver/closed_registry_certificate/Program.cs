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
            if(op.OperandType==OperandType.InlineField&&m.DeclaringType==typeof(PyModules)&&m.Name=="RegisterNative")field=module.ResolveField(v,ta,ma)??throw new InvalidDataException("null field token");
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

    static string HashFile(string path){using var file=File.OpenRead(path);return Convert.ToHexString(SHA256.HashData(file)).ToLowerInvariant();}
    static string SourceHash(string root){
        var fs=new SortedSet<string>(StringComparer.Ordinal);
        string[] extensions=[".cs",".csproj",".props",".targets",".txt"];
        void Walk(string dir){
            if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("linked source directory");
            foreach(string p in Directory.EnumerateFileSystemEntries(dir)){
                var attrs=File.GetAttributes(p);
                if((attrs&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("linked source path");
                if((attrs&FileAttributes.Directory)!=0){if(Path.GetFileName(p) is not ("bin" or "obj"))Walk(p);}
                else if(extensions.Contains(Path.GetExtension(p),StringComparer.Ordinal)){fs.Add(Path.GetRelativePath(root,p).Replace(Path.DirectorySeparatorChar,'/'));}
            }
        }
        Walk(Path.Combine(root,"runtime/RyuPy.Runtime"));Walk(Path.Combine(root,"runtime/RyuPy.CPython"));
        foreach(var n in new[]{"runtime/Directory.Build.props","runtime/Directory.Build.targets","Directory.Build.props","Directory.Build.targets"}){
            var p=Path.Combine(root,n);if(File.Exists(p)){if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("linked build props");fs.Add(n);}
        }
        using var h=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach(var n in fs){
            var bytes=File.ReadAllBytes(Path.Combine(root,n));var name=System.Text.Encoding.UTF8.GetBytes(n);
            byte[] length=new byte[8];System.Buffers.Binary.BinaryPrimitives.WriteInt32LittleEndian(length,name.Length);h.AppendData(length.AsSpan(0,4));h.AppendData(name);
            System.Buffers.Binary.BinaryPrimitives.WriteInt64LittleEndian(length,bytes.LongLength);h.AppendData(length);h.AppendData(bytes);
        }
        if(fs.Count!=676)throw new InvalidDataException("audited runtime source count changed");
        return Convert.ToHexString(h.GetHashAndReset()).ToLowerInvariant();
    }
    static int NativeBody(object? fn,string owner,string method){
        const BindingFlags flags=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
        var function=fn as PyFunction??throw new InvalidDataException("native function identity missing");
        var bt=typeof(PyFunction);
        var body=(Delegate?)(bt.GetProperty("Body",flags)?.GetValue(function)??bt.GetField("Body",flags)?.GetValue(function));
        if(body?.Target is null)throw new InvalidDataException("native function body missing");
        var actual=body.Target.GetType().GetFields(flags).Where(x=>typeof(Delegate).IsAssignableFrom(x.FieldType)).Select(x=>(Delegate?)x.GetValue(body.Target)).Where(x=>x is not null).Single()!;
        if(actual.Method.DeclaringType?.FullName!="RyuPy.Runtime."+owner+"+<>c"||actual.Method.Name!=method)throw new InvalidDataException("native effect factory method changed");
        return actual.Method.MetadataToken;
    }
    static void Main(string[] args){
        if(args.Length!=3)throw new InvalidDataException("certificate arguments");
        const string expectedSource="4189b948d8f4f22930b70d9377c0cb900a9ed61dcd60d4388ab85d8524247c47";
        var sourceSha=SourceHash(args[0]);if(sourceSha!=expectedSource)throw new InvalidDataException("native effect source changed; explicit package profile not certified");
        var asm=typeof(PyModules).Assembly;var module=typeof(PyModules).Module;var all=new Dictionary<int,MethodBase>();
        string sha=HashFile(asm.Location);if(sha!=HashFile(args[1]))throw new InvalidDataException("actual embedded runtime differs from certificate assembly");
        const BindingFlags flags=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance|BindingFlags.DeclaredOnly;
        foreach(Type t in asm.GetTypes()){
            foreach(var m in t.GetMethods(flags).Cast<MethodBase>().Concat(t.GetConstructors(flags)))if(m.Module==module)all[m.MetadataToken]=m;
            if(t.TypeInitializer is {} c&&c.Module==module)all[c.MetadataToken]=c;
        }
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
        if(rows.Count!=71||callers!=22||rows.Count(x=>x.ForwardArg==0)!=1||!names.SequenceEqual(new string[]{"__future__","_thread","argparse","atexit","base64","binascii","bisect","builtins","codecs","collections","collections.abc","contextlib","copy","dataclasses","datetime","decimal","enum","errno","functools","getopt","gettext","gzip","hashlib","hmac","html","http","http.client","importlib","importlib.machinery","importlib.metadata","importlib.resources","importlib.util","inspect","io","itertools","json","logging","math","operator","optparse","os","os.path","pathlib","random","re","shutil","sqlite3","ssl","stat","string","sys","textwrap","threading","time","traceback","types","typing","unicodedata","unittest","urllib","urllib.error","urllib.parse","urllib.request","warnings","weakref","xml","xml.etree","xml.etree.ElementTree","zipfile","zlib"})||all.Count!=8980||bodies!=8839||reflective.Count!=0)throw new InvalidDataException("actual registry census does not match independent CLR witness");
        // Separate actual fresh base observer from direct registration supersets.
        PySystem.InitializeCompiledBase("literal-registry-census.py",[]);
        var registry=(IDictionary)typeof(PyModules).GetField("Registry",BindingFlags.NonPublic|BindingFlags.Static)!.GetValue(null)!;
        var actual=registry.Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        if(actual.Length!=68||!actual.SequenceEqual(names.Where(n=>n is not ("inspect" or "gettext"))))throw new InvalidDataException("actual base census differs");
        // Actual base registry metadata and real exposed builtin/native identities.
        const BindingFlags reflect=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
        foreach(DictionaryEntry kv in registry){
            var row=kv.Value!;var t=row.GetType();
            if(!(bool)t.GetProperty("NativeRegistration",reflect)!.GetValue(row)!||(string)t.GetProperty("File",reflect)!.GetValue(row)! != "")
                throw new InvalidDataException("native registration source-file authority changed");
        }
        var builtinStore=(PyDict)asm.GetType("RyuPy.Runtime.PyModuleBuiltins",true)!.GetField("Default",reflect)!.GetValue(null)!;
        var builtinKeys=builtinStore.Keys.Cast<string>().OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        if(!builtinKeys.SequenceEqual(new string[]{"ArithmeticError","AssertionError","AttributeError","BaseException","BufferError","BytesWarning","DeprecationWarning","EOFError","Ellipsis","EnvironmentError","Exception","FileExistsError","FileNotFoundError","FutureWarning","GeneratorExit","IOError","ImportError","ImportWarning","IndexError","IsADirectoryError","KeyError","KeyboardInterrupt","LookupError","MemoryError","ModuleNotFoundError","NameError","NotADirectoryError","NotImplemented","NotImplementedError","OSError","OverflowError","PendingDeprecationWarning","PermissionError","RecursionError","ResourceWarning","RuntimeError","RuntimeWarning","StopAsyncIteration","StopIteration","SyntaxError","SyntaxWarning","SystemExit","TypeError","UnboundLocalError","UnicodeDecodeError","UnicodeEncodeError","UnicodeError","UnicodeWarning","UserWarning","ValueError","Warning","ZeroDivisionError","__build_class__","__import__","__name__","__package__","abs","all","any","ascii","bool","bytearray","bytes","callable","chr","classmethod","complex","delattr","dict","dir","divmod","enumerate","exit","filter","float","format","frozenset","getattr","globals","hasattr","hash","hex","id","input","int","isinstance","issubclass","iter","len","list","locals","map","max","memoryview","min","next","object","oct","open","ord","pow","print","property","quit","range","repr","reversed","round","set","setattr","slice","sorted","staticmethod","str","sum","super","tuple","type","vars","zip"}))throw new InvalidDataException("actual builtin authority inventory changed");
        var sys=PyModules.Import("sys");
        if(!ReferenceEquals(sys.GetAttr("version_info"),PySystemVersion.VersionInfo)||sys.GetAttr("modules") is not PyModuleView||PyModules.Import("os").GetAttr("environ") is not PyEnvironment)
            throw new InvalidDataException("native receiver authority identity changed");
        var future=PyModules.Import("__future__");
        if(future.GetAttr("division")!.GetType().FullName!="RyuPy.Runtime.PyFuture+Feature"||future.GetAttr("annotations")!.GetType().FullName!="RyuPy.Runtime.PyFuture+Feature")
            throw new InvalidDataException("future feature identity changed");
        int lru=NativeBody(PyModules.Import("functools").GetAttr("lru_cache"),"PyFunctools","<CreateAttributes>b__3_4");
        int warn=NativeBody(PyModules.Import("warnings").GetAttr("warn"),"PyWarnings","<CreateAttributes>b__1_0");
        if(lru!=100670767||warn!=100672179)throw new InvalidDataException("actual native effect method token changed");
        var certificate=new{schema=1,sdk="10.0.403",audit_source_sha256=sourceSha,runtime_sha256=sha,
            native_names=names,builtin_names=builtinKeys,actual_base=actual,methods=all.Count,bodies,callers,sites=rows.Count,forwarded=rows.Count(r=>r.ForwardArg==0),lru_token=lru,warn_token=warn,native_files_empty=true,effect_contract="closed-native-package-plain-v1"};
        File.WriteAllText(args[2],JsonSerializer.Serialize(certificate));
    }
}

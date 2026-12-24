// 读取真实产物 PE 指令。仅输出指向 Runtime 的直接冷绑定及两个真正的应用初始化器；不执行应用。
using System; using System.IO; using System.Linq; using System.Reflection; using System.Reflection.Emit;
using System.Reflection.Metadata; using System.Reflection.Metadata.Ecma335; using System.Reflection.PortableExecutable;
using System.Collections.Generic;
var opcodes=typeof(OpCodes).GetFields(BindingFlags.Static|BindingFlags.Public).Where(f=>f.FieldType==typeof(OpCode))
    .Select(f=>(OpCode)f.GetValue(null)!).GroupBy(v=>v.Value).ToDictionary(g=>g.Key,g=>g.First());
using var pe=new PEReader(File.OpenRead(args[0])); var md=pe.GetMetadataReader();
var registrations=new Dictionary<string,(string init,string abi)>();
var getters=new Dictionary<string,string>();
var seals=new HashSet<string>();
var relative=new List<(string method,string getter)>();
var classImports=new List<(string method,string target)>();
foreach(var h in md.MethodDefinitions) {
    var m=md.GetMethodDefinition(h); if(m.RelativeVirtualAddress==0)continue;
    var r=pe.GetMethodBody(m.RelativeVirtualAddress).GetILReader(); var hist=new Queue<(OpCode op,string? text)>();
    while(r.RemainingBytes>0) {
        int k=r.ReadByte();if(k==254)k=0xfe00|r.ReadByte();var op=opcodes[unchecked((short)k)];string? s=null;
        if(op.Value==OpCodes.Ldstr.Value)s=md.GetUserString(MetadataTokens.UserStringHandle(r.ReadInt32()&0xffffff));
        else if(op.OperandType==OperandType.InlineMethod) {
            var e=MetadataTokens.EntityHandle(r.ReadInt32());
            if(e.Kind==HandleKind.MethodDefinition)s=MetadataTokens.GetToken(e).ToString("x8")+":"+md.GetString(md.GetMethodDefinition((MethodDefinitionHandle)e).Name);
            if(e.Kind==HandleKind.MemberReference) {
                var mr=md.GetMemberReference((MemberReferenceHandle)e);
                var member=md.GetString(mr.Name);
                if(mr.Parent.Kind==HandleKind.TypeReference) {
                    var type=md.GetTypeReference((TypeReferenceHandle)mr.Parent);
                    if(type.ResolutionScope.Kind==HandleKind.AssemblyReference){
                        var assembly=md.GetString(md.GetAssemblyReference((AssemblyReferenceHandle)type.ResolutionScope).Name);
                        s=assembly+"/"+md.GetString(type.Namespace)+"."+md.GetString(type.Name)+"::"+member;
                    }
                }
                if(md.GetString(m.Name)=="__init_functions" && op==OpCodes.Call &&
                    member is "RegisterSourceLocated" or "RegisterRetryAwareSourceLocated" or "RegisterCallableRetrySourceLocated") {
                    var x=hist.TakeLast(16).ToArray();
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || x.Length!=16 || x[0].op!=OpCodes.Ldstr ||
                       x[7].op!=OpCodes.Ldnull || x[8].op!=OpCodes.Ldftn || x[8].text is null || x[9]!=(OpCodes.Newobj,"RyuPy.Runtime/RyuPy.Runtime.PyModuleInit::.ctor"))
                        throw new BadImageFormatException("no actual cold registration");
                    registrations.Add(x[0].text!,(x[8].text!,member));
                    if(x[11].op!=OpCodes.Ldftn || x[11].text is null || x[12]!=(OpCodes.Newobj,"RyuPy.Runtime/RyuPy.Runtime.PyModuleGet::.ctor"))
                        throw new BadImageFormatException("registration not using actual getter");
                    getters.Add(x[11].text!,x[0].text!);
                }
                if(md.GetString(m.Name)=="__init_functions" && member=="RegisterInstanceSourceLocated"){
                    var x=hist.TakeLast(9).ToArray();
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || op!=OpCodes.Call || x.Length!=9 || x[0].op!=OpCodes.Ldstr ||
                        x[7].op!=OpCodes.Ldftn || x[8]!=(OpCodes.Newobj,"RyuPy.Runtime/RyuPy.Runtime.PyModuleExecute::.ctor"))
                        throw new BadImageFormatException("no actual instance execute");
                    Console.WriteLine("INSTANCE "+x[0].text+" "+x[7].text);
                }
                if(member is "PrepareHardNamedFromList" or "ReadHardNamedFromList" or "ReadLinkedPackageMember" or "FrozenRelativeFromList" or "ReadFrozenRelative"){
                    if(op!=OpCodes.Call || s is null || !s.StartsWith("RyuPy.Runtime/RyuPy.Runtime."))throw new BadImageFormatException("invalid runtime op");
                    string more="";
                    if(member=="ReadLinkedPackageMember"){
                        var pair=hist.TakeLast(2).ToArray();
                        if(pair.Length!=2 || !pair.All(z=>z.op==OpCodes.Ldstr))throw new BadImageFormatException("missing actual cold package member");
                        more=" "+pair[0].text+" "+pair[1].text;
                    }
                    Console.WriteLine("OP "+member+" "+md.GetString(m.Name)+more);
                }
                if(member=="SealHardNamedSource"){
                    var z=hist.TakeLast(4).ToArray();
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || op!=OpCodes.Call || z.Length!=4 ||
                        z[0].op!=OpCodes.Ldstr || z[1].op!=OpCodes.Ldnull || z[2].op!=OpCodes.Ldftn ||
                        !registrations.TryGetValue(z[0].text!,out var rr) || rr.init!=z[2].text ||
                        z[3]!=(OpCodes.Newobj,"RyuPy.Runtime/RyuPy.Runtime.PyModuleInit::.ctor"))throw new BadImageFormatException("seal without matching actual registration");
                    seals.Add(z[0].text!);
                    Console.WriteLine("SEAL "+z[0].text+" "+rr.init+" "+rr.abi);
                }
                if(member=="PrepareHardRelativeFromList"){
                    var x=hist.TakeLast(3).ToArray();
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || op!=OpCodes.Call || x.Length!=3
                        || x[0].op!=OpCodes.Ldnull || x[1].op!=OpCodes.Ldftn || x[1].text is null
                        || x[2]!=(OpCodes.Newobj,"RyuPy.Runtime/RyuPy.Runtime.PyModuleGet::.ctor"))
                        throw new BadImageFormatException("relative prepare without actual lexical defining source getter");
                    relative.Add((md.GetString(m.Name),x[1].text!));
                }
                if(member=="Import" && s=="RyuPy.Runtime/RyuPy.Runtime.PyModules::Import" && op==OpCodes.Call
                    && hist.LastOrDefault().op==OpCodes.Ldstr) {
                    classImports.Add((md.GetString(m.Name),hist.Last().text!));
                    Console.WriteLine("IMPORT "+md.GetString(m.Name)+" "+hist.Last().text);
                }
                if(member=="FinalizeOrdinaryClass" && s=="RyuPy.Runtime/RyuPy.Runtime.PyOps::FinalizeOrdinaryClass" && op==OpCodes.Call){
                    Console.WriteLine("CLASS_FINISH "+md.GetString(m.Name));
                }
                if(member=="BindWarmSourceChild") {
                    var h8=hist.TakeLast(8).ToArray(); string init="RyuPy.Runtime/RyuPy.Runtime.PyModuleInit::.ctor";
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::BindWarmSourceChild" || op!=OpCodes.Call
                        || md.GetString(m.Name)!="__init_functions" || h8.Length!=8 || h8[0].op!=OpCodes.Ldstr || h8[1].op!=OpCodes.Ldstr
                        || h8[2].op!=OpCodes.Ldnull || h8[3].op!=OpCodes.Ldftn || h8[3].text is null || h8[4]!=(OpCodes.Newobj,init)
                        || h8[5].op!=OpCodes.Ldnull || h8[6].op!=OpCodes.Ldftn || h8[6].text is null || h8[7]!=(OpCodes.Newobj,init)
                        || h8[3].text==h8[6].text) throw new BadImageFormatException("incorrect cold source registration");
                    if(!registrations.TryGetValue(h8[0].text!,out var p) || !registrations.TryGetValue(h8[1].text!,out var c)
                        || p.init!=h8[3].text || c.init!=h8[6].text) throw new BadImageFormatException("binding is not the actual source registration");
                    Console.WriteLine(h8[0].text+" "+h8[1].text);
                    Console.WriteLine("VERIFIED "+h8[0].text+" "+p.init+" "+p.abi+" "+h8[1].text+" "+c.init+" "+c.abi);
                }
            }
        } else r.Offset+=op.OperandType switch{OperandType.InlineNone=>0,OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar or OperandType.ShortInlineI=>1,
            OperandType.InlineVar=>2,OperandType.InlineI8 or OperandType.InlineR=>8,OperandType.InlineSwitch=>4+4*r.ReadInt32(),_=>4};
        hist.Enqueue((op,s));if(hist.Count>24)hist.Dequeue();
    }
}

foreach(var row in relative){
    if(!getters.TryGetValue(row.getter,out string? owner) || !seals.Contains(owner)
       || !registrations.TryGetValue(owner,out var registered))
        throw new BadImageFormatException("relative getter not same registered and sealed source");
    Console.WriteLine("RELATIVE "+row.method+" "+owner+" getter="+row.getter+" init="+registered.init);
}

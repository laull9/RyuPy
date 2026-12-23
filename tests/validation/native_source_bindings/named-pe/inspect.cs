// 读取真实产物 PE 指令。仅输出指向 Runtime 的直接冷绑定及真正的应用初始化器与每个 prepare/read 操作；不执行应用。
using System; using System.IO; using System.Linq; using System.Reflection; using System.Reflection.Emit;
using System.Reflection.Metadata; using System.Reflection.Metadata.Ecma335; using System.Reflection.PortableExecutable;
using System.Collections.Generic;
var opcodes=typeof(OpCodes).GetFields(BindingFlags.Static|BindingFlags.Public).Where(f=>f.FieldType==typeof(OpCode))
    .Select(f=>(OpCode)f.GetValue(null)!).GroupBy(v=>v.Value).ToDictionary(g=>g.Key,g=>g.First());
using var pe=new PEReader(File.OpenRead(args[0])); var md=pe.GetMetadataReader();
foreach(var h in md.MethodDefinitions) {
    var m=md.GetMethodDefinition(h); if(m.RelativeVirtualAddress==0)continue;
    var r=pe.GetMethodBody(m.RelativeVirtualAddress).GetILReader(); var hist=new Queue<(OpCode op,string? text)>();
    while(r.RemainingBytes>0) {
        int k=r.ReadByte();if(k==254)k=0xfe00|r.ReadByte();var op=opcodes[unchecked((short)k)];string? s=null;
        if(op.Value==OpCodes.Ldstr.Value)s=md.GetUserString(MetadataTokens.UserStringHandle(r.ReadInt32()&0xffffff));
        else if(op.OperandType==OperandType.InlineMethod) {
            var e=MetadataTokens.EntityHandle(r.ReadInt32());
            if(e.Kind==HandleKind.MethodDefinition)s=md.GetString(md.GetMethodDefinition((MethodDefinitionHandle)e).Name);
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
                if(member=="SealHardNamedSource") {
                    var tail=hist.TakeLast(4).ToArray(); string init="RyuPy.Runtime/RyuPy.Runtime.PyModuleInit::.ctor";
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || op!=OpCodes.Call
                        || md.GetString(m.Name)!="__init_functions" || tail.Length!=4 || tail[0].op!=OpCodes.Ldstr
                        || tail[1].op!=OpCodes.Ldnull || tail[2].op!=OpCodes.Ldftn || tail[2].text is null || tail[3]!=(OpCodes.Newobj,init))
                        throw new BadImageFormatException("missing real module initializer");
                    Console.WriteLine("SEAL "+tail[0].text);
                }
                if(member is "PrepareHardNamedFromList" or "ReadHardNamedFromList") {
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || op!=OpCodes.Call) throw new BadImageFormatException("invalid owner");
                    Console.WriteLine((member[0]=='P'?"PREP ":"READ ")+md.GetString(m.Name));
                }
            }
        } else r.Offset+=op.OperandType switch{OperandType.InlineNone=>0,OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar or OperandType.ShortInlineI=>1,
            OperandType.InlineVar=>2,OperandType.InlineI8 or OperandType.InlineR=>8,OperandType.InlineSwitch=>4+4*r.ReadInt32(),_=>4};
        hist.Enqueue((op,s));if(hist.Count>8)hist.Dequeue();
    }
}

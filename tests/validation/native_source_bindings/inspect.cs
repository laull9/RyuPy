// 读取真实产物 PE 指令。仅输出指向 Runtime 的直接冷绑定及两个真正的应用初始化器；不执行应用。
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
                if(member=="BindWarmSourceChild") {
                    var h8=hist.ToArray(); string init="RyuPy.Runtime/RyuPy.Runtime.PyModuleInit::.ctor";
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::BindWarmSourceChild" || op!=OpCodes.Call
                        || md.GetString(m.Name)!="__init_functions" || h8.Length!=8 || h8[0].op!=OpCodes.Ldstr || h8[1].op!=OpCodes.Ldstr
                        || h8[2].op!=OpCodes.Ldnull || h8[3].op!=OpCodes.Ldftn || h8[3].text is null || h8[4]!=(OpCodes.Newobj,init)
                        || h8[5].op!=OpCodes.Ldnull || h8[6].op!=OpCodes.Ldftn || h8[6].text is null || h8[7]!=(OpCodes.Newobj,init)
                        || h8[3].text==h8[6].text) throw new BadImageFormatException("incorrect cold source registration");
                    Console.WriteLine(h8[0].text+" "+h8[1].text);
                }
            }
        } else r.Offset+=op.OperandType switch{OperandType.InlineNone=>0,OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar or OperandType.ShortInlineI=>1,
            OperandType.InlineVar=>2,OperandType.InlineI8 or OperandType.InlineR=>8,OperandType.InlineSwitch=>4+4*r.ReadInt32(),_=>4};
        hist.Enqueue((op,s));if(hist.Count>8)hist.Dequeue();
    }
}

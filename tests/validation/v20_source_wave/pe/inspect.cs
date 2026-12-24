// 读取真实产物 PE 指令。仅输出指向 Runtime 的直接冷绑定及两个真正的应用初始化器；不执行应用。
using System; using System.IO; using System.Linq; using System.Reflection; using System.Reflection.Emit;
using System.Reflection.Metadata; using System.Reflection.Metadata.Ecma335; using System.Reflection.PortableExecutable;
using System.Collections.Generic;
var opcodes=typeof(OpCodes).GetFields(BindingFlags.Static|BindingFlags.Public).Where(f=>f.FieldType==typeof(OpCode))
    .Select(f=>(OpCode)f.GetValue(null)!).GroupBy(v=>v.Value).ToDictionary(g=>g.Key,g=>g.First());
using var pe=new PEReader(File.OpenRead(args[0])); var md=pe.GetMetadataReader();
var opens=new List<(string owner,string method,string mode)>();
var imports=new List<(string owner,string source,string method,string mode,string[] keys)>();
var registrations=new Dictionary<string,(string init,string abi)>();
foreach(var h in md.MethodDefinitions) {
    var m=md.GetMethodDefinition(h); if(m.RelativeVirtualAddress==0)continue;
    var r=pe.GetMethodBody(m.RelativeVirtualAddress).GetILReader(); var hist=new Queue<(OpCode op,string? text)>();
    while(r.RemainingBytes>0) {
        int k=r.ReadByte();if(k==254)k=0xfe00|r.ReadByte();var op=opcodes[unchecked((short)k)];string? s=null;
        if(op.Value==OpCodes.Ldstr.Value)s=md.GetUserString(MetadataTokens.UserStringHandle(r.ReadInt32()&0xffffff));
        else if(op==OpCodes.Ldc_I4)s=r.ReadInt32().ToString();
        else if(op==OpCodes.Ldc_I4_S)s=r.ReadSByte().ToString();
        else if(op.Name?.StartsWith("ldc.i4.")==true)s=op.Name=="ldc.i4.m1"?"-1":op.Name[7..];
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
                }
                if(member is "OpenFlowStar" or "OpenHiddenFlowStar" or "RecordFlowStar" or "ImportFlowStar" or "ImportHiddenFlowStar" or "OpenAnnotationFlowStar" or "ImportAnnotationFlowStar" or "ImportStar"){
                    if(s!="RyuPy.Runtime/RyuPy.Runtime.PyModules::"+member || op!=OpCodes.Call)
                        throw new BadImageFormatException("wrong flow ABI");
                    var method=MetadataTokens.GetToken(h).ToString("x8")+":"+md.GetString(m.Name);
                    if(member is "OpenFlowStar" or "OpenHiddenFlowStar" or "OpenAnnotationFlowStar") {
                        var key=hist.Last(); if (key.op!=OpCodes.Ldstr || key.text is null) throw new BadImageFormatException("flow owner");
                        opens.Add((key.text,method,member=="OpenAnnotationFlowStar"?"annotation":member=="OpenHiddenFlowStar"?"hidden":"flow"));
                    } else if(member=="RecordFlowStar") {
                        var key=hist.TakeLast(2).ToArray(); if(key.Length!=2||key.Any(v=>v.op!=OpCodes.Ldstr||v.text is null)) throw new BadImageFormatException("flow record");
                        Console.WriteLine("RECORD "+key[0].text+" "+key[1].text+" "+method);
                    } else {
                        var siteArgs=StarArguments(hist);
                        imports.Add((siteArgs.owner,siteArgs.source,method,member=="ImportAnnotationFlowStar"?"annotation":member=="ImportHiddenFlowStar"?"hidden":member=="ImportFlowStar"?"flow":"static",siteArgs.keys));
                    }
                }

            }
        } else r.Offset+=op.OperandType switch{OperandType.InlineNone=>0,OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar or OperandType.ShortInlineI=>1,
            OperandType.InlineVar=>2,OperandType.InlineI8 or OperandType.InlineR=>8,OperandType.InlineSwitch=>4+4*r.ReadInt32(),_=>4};
        hist.Enqueue((op,s));if(hist.Count>2048)hist.Dequeue();
    }
}

foreach(var item in opens){
    if(!registrations.TryGetValue(item.owner,out var registered) || registered.init!=item.method)
        throw new BadImageFormatException("flow ledger opened outside the registered actual init");
    Console.WriteLine(("OPEN "+item.mode+" ")+item.owner+" "+item.method+" "+registered.abi);
}

foreach(var import in imports) {
    if(!registrations.TryGetValue(import.owner,out var caller) || caller.init!=import.method)
        throw new BadImageFormatException("star site outside actual registered consumer init");
    if(import.mode!="static" && !opens.Any(o=>o.owner==import.source && o.mode==import.mode))
        throw new BadImageFormatException("star site lacks same-mode actual source opening");
    Console.WriteLine(("IMPORT "+import.mode+" ")+import.owner+" "+import.source+" "+string.Join(",",import.keys)+" "+import.method);
}
// CIL 数组必须由直接常量和实际 StoreElement 序列构成，逐个核长度和索引；
// 不在该方法体按字符串猜测来源，直接还原调用栈五个实参。
static (string owner,string source,string[] keys) StarArguments(Queue<(OpCode op,string? text)> history) {
    var h=history.ToArray();int i=h.Length-1;
    var indexes=new List<int>(); var keys=new List<string>();
    while(i>=3 && (h[i].op==OpCodes.Stelem || h[i].op==OpCodes.Stelem_Ref)) {
        if(h[i-1].op!=OpCodes.Ldstr || h[i-1].text is null || h[i-3].op!=OpCodes.Dup ||
           !int.TryParse(h[i-2].text,out int index))
            throw new BadImageFormatException("star key array is not directly emitted");
        indexes.Add(index); keys.Add(h[i-1].text!); i-=4;
    }
    if(i<5 || h[i].op!=OpCodes.Newarr || !int.TryParse(h[i-1].text,out int count) || count!=indexes.Count ||
       !indexes.SequenceEqual(Enumerable.Range(0,count).Reverse()) || h[i-2].text!="0" ||
       h[i-3].op!=OpCodes.Ldstr || h[i-4].op!=OpCodes.Ldstr || h[i-5].op!=OpCodes.Ldstr)
        throw new BadImageFormatException("star call missing actual ordered arguments");
    keys.Reverse(); return (h[i-5].text!,h[i-4].text!,keys.ToArray());
}

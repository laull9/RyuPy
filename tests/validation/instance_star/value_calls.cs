using System;
using System.IO;
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Collections.Generic;
using System.Linq;
var opcodes = typeof(OpCodes).GetFields(BindingFlags.Static | BindingFlags.Public)
    .Where(f=>f.FieldType == typeof(OpCode)).Select(f=>(OpCode)f.GetValue(null)!)
    .GroupBy(op=>op.Value).ToDictionary(g=>g.Key,g=>g.First());
bool recipes=args.Length>0 && args[0]=="--sites";
foreach(string path in recipes?args.Skip(1):args) {
 using var pe = new PEReader(File.OpenRead(path));
 var md=pe.GetMetadataReader();
 foreach(var h in md.MethodDefinitions) {
  var m=md.GetMethodDefinition(h);
  if(m.RelativeVirtualAddress==0) continue;
  var reader=pe.GetMethodBody(m.RelativeVirtualAddress).GetILReader();
  var calls=new List<string>();
  string? previous=null;
  while(reader.RemainingBytes>0) {
   string? literal=previous;previous=null;
   int offset=reader.Offset;
   int k=reader.ReadByte();
   if(k==254)k=0xfe00|reader.ReadByte();
   var op=opcodes[unchecked((short)k)];
   if(op.Value==OpCodes.Ldstr.Value){previous=md.GetUserString(MetadataTokens.UserStringHandle(reader.ReadInt32() & 0x00ffffff));continue;}
   if(op.OperandType==OperandType.InlineMethod){
    EntityHandle e=MetadataTokens.EntityHandle(reader.ReadInt32());
    if(e.Kind!=HandleKind.MemberReference)continue;
    var mr=md.GetMemberReference((MemberReferenceHandle)e);
    string name=md.GetString(mr.Name);
    if(name is "ImportQualifiedSite" or "PublishQualifiedValueSite" or "BindQualifiedModuleObjects" or "ImportQualifiedModuleObject" or "BindQualifiedRegistryTree" or "BindQualifiedPackageFromList" or "BindQualifiedValueFlow" or "BindQualifiedParentSearch"){
      if (mr.Parent.Kind != HandleKind.TypeReference) throw new BadImageFormatException();
      var type=md.GetTypeReference((TypeReferenceHandle)mr.Parent);
      string parent=md.GetString(type.Name);
      if(type.ResolutionScope.Kind != HandleKind.AssemblyReference || op.Value != OpCodes.Call.Value)
       throw new BadImageFormatException("not a direct assembly call");
      var assembly=md.GetAssemblyReference((AssemblyReferenceHandle)type.ResolutionScope);
      if(md.GetString(assembly.Name)!="RyuPy.Runtime" || md.GetString(type.Namespace)!="RyuPy.Runtime")
       throw new BadImageFormatException("unexpected reference owner");
      if(parent!="PyModuleInstances" || literal is null)throw new BadImageFormatException("wrong receiver or nonliteral final argument");
      calls.Add((name=="PublishQualifiedValueSite" || (recipes && (name=="ImportQualifiedSite" || name=="ImportQualifiedModuleObject")))?name+":"+literal:name);
    }
    continue;
   }
   reader.Offset+=op.OperandType switch{
    OperandType.InlineNone=>0,
    OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar or OperandType.ShortInlineI=>1,
    OperandType.InlineVar=>2,
    OperandType.InlineI8 or OperandType.InlineR=>8,
    OperandType.InlineSwitch=>4+4*reader.ReadInt32(),
    _=>4
   };
  }
  if(calls.Count>0)Console.WriteLine(md.GetString(m.Name)+" "+String.Join(" ",calls));
 }
}

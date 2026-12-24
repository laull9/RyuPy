
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using var pe = new PEReader(File.OpenRead(args[0]));
var md = pe.GetMetadataReader();
var ops = typeof(OpCodes).GetFields(BindingFlags.Public | BindingFlags.Static)
    .Where(f => f.FieldType == typeof(OpCode)).Select(f => (OpCode)f.GetValue(null)!)
    .GroupBy(op => unchecked((ushort)op.Value)).ToDictionary(g => g.Key, g => g.First());
var fields = new List<object>();
var refs = new List<object>();
string Owner(TypeDefinitionHandle h) { var d=md.GetTypeDefinition(h);return md.GetString(d.Namespace)+"."+md.GetString(d.Name); }
foreach (var h in md.FieldDefinitions)
{
    var field = md.GetFieldDefinition(h);
    if (Owner(field.GetDeclaringType()) != "RyuPy.Generated.Module") continue;
    fields.Add(new { name=md.GetString(field.Name), privateStatic=(field.Attributes & FieldAttributes.FieldAccessMask)==FieldAttributes.Private && (field.Attributes & FieldAttributes.Static)!=0 });
}
foreach (var h in md.MethodDefinitions)
{
    var method=md.GetMethodDefinition(h);
    string from=md.GetString(method.Name), owner=Owner(method.GetDeclaringType());
    if (method.RelativeVirtualAddress==0) continue;
    var bytes=pe.GetMethodBody(method.RelativeVirtualAddress).GetILBytes()!;
    for (int i=0;i<bytes.Length;)
    {
        int at=i;ushort code=bytes[i++];
        if(code==0xfe)code=(ushort)(0xfe00|bytes[i++]);
        var op=ops[code];
        int size=op.OperandType switch {
            OperandType.InlineNone=>0,
            OperandType.ShortInlineI or OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar=>1,
            OperandType.InlineVar=>2,
            OperandType.InlineI8 or OperandType.InlineR=>8,
            OperandType.InlineSwitch=>4+4*BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i,4)),
            _=>4
        };
        if(op.OperandType is OperandType.InlineField or OperandType.InlineMethod or OperandType.InlineTok)
        {
            var tok=MetadataTokens.EntityHandle(BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i,4)));
            if(tok.Kind==HandleKind.FieldDefinition)
            {
                var f=md.GetFieldDefinition((FieldDefinitionHandle)tok);
                if(Owner(f.GetDeclaringType())=="RyuPy.Generated.Module")
                    refs.Add(new {from,owner,at,op=op.Name,target=md.GetString(f.Name),kind="field"});
            }
            else if(tok.Kind==HandleKind.MethodDefinition)
            {
                var m=md.GetMethodDefinition((MethodDefinitionHandle)tok);
                string name=md.GetString(m.Name);
                if(name.StartsWith("__cold_")) refs.Add(new {from,owner,at,op=op.Name,target=name,kind="method"});
            }
        }
        i+=size;
        if(i>bytes.Length)throw new InvalidDataException("bad IL");
    }
}
Console.WriteLine(JsonSerializer.Serialize(new {fields,refs}));

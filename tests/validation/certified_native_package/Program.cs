// 检查实际编译的PE指令与EH，而不是把编译计划当真实调用。
using System;
using System.Buffers.Binary;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Text.Json;

bool matcherOnly = args.Length == 2 && args[0] == "--matcher";
using var pe = new PEReader(File.OpenRead(matcherOnly ? args[1] : args[0]));
var md = pe.GetMetadataReader();
if (matcherOnly)
{
    var type = md.TypeDefinitions.Select(h => md.GetTypeDefinition(h)).Single(t => md.GetString(t.Name) == "PyExceptionMatch");
    var matcherInitializer = type.GetMethods().Select(md.GetMethodDefinition).Single(m => md.GetString(m.Name) == ".cctor");
    var bytes = pe.GetMethodBody(matcherInitializer.RelativeVirtualAddress).GetILBytes()!;
    var opcodes = typeof(OpCodes).GetFields(BindingFlags.Public | BindingFlags.Static)
        .Where(f => f.FieldType == typeof(OpCode)).Select(f => (OpCode)f.GetValue(null)!)
        .GroupBy(op => unchecked((ushort)op.Value)).ToDictionary(g => g.Key, g => g.First());
    var refs = new System.Collections.Generic.List<object>();
    for (int i = 0; i < bytes.Length;)
    {
        int at = i; ushort code = bytes[i++];
        if (code == 0xfe) code = (ushort)(0xfe00 | bytes[i++]);
        var op = opcodes[code];
        int size = op.OperandType switch
        {
            OperandType.InlineNone => 0,
            OperandType.ShortInlineI or OperandType.ShortInlineBrTarget or OperandType.ShortInlineVar => 1,
            OperandType.InlineVar => 2,
            OperandType.InlineI8 or OperandType.InlineR => 8,
            OperandType.InlineSwitch => 4 + 4 * BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i, 4)),
            _ => 4
        };
        if (op.OperandType is OperandType.InlineMethod or OperandType.InlineField or OperandType.InlineTok)
        {
            var token = MetadataTokens.EntityHandle(BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i, 4)));
            string? name = null; string? owner = null;
            if (token.Kind == HandleKind.MethodDefinition)
            {
                var m = md.GetMethodDefinition((MethodDefinitionHandle)token);
                name = md.GetString(m.Name); owner = md.GetString(md.GetTypeDefinition(m.GetDeclaringType()).Name);
            }
            else if (token.Kind == HandleKind.FieldDefinition)
            {
                var field = md.GetFieldDefinition((FieldDefinitionHandle)token);
                name = md.GetString(field.Name); owner = md.GetString(md.GetTypeDefinition(field.GetDeclaringType()).Name);
            }
            else if (token.Kind == HandleKind.MemberReference)
            {
                var member = md.GetMemberReference((MemberReferenceHandle)token);
                name = md.GetString(member.Name);
                if (member.Parent.Kind == HandleKind.TypeDefinition) owner = md.GetString(md.GetTypeDefinition((TypeDefinitionHandle)member.Parent).Name);
                if (member.Parent.Kind == HandleKind.TypeReference) owner = md.GetString(md.GetTypeReference((TypeReferenceHandle)member.Parent).Name);
            }
            if (owner is not null && (owner.StartsWith("PySqlite") || owner == "PyExceptionHierarchy"))
                refs.Add(new { at, opcode = op.Name, owner, name });
        }
        i += size;
        if (i > bytes.Length) throw new InvalidDataException("invalid matcher IL");
    }
    Console.WriteLine(JsonSerializer.Serialize(new { type="PyExceptionMatch", method=".cctor", references=refs }));
    return;
}
var defs = md.MethodDefinitions.Select(h => (h, d: md.GetMethodDefinition(h))).ToArray();
var main = defs.Single(x => md.GetString(x.d.Name) == "Main").d;
var wrapped = defs.Where(x => md.GetString(x.d.Name) == "__init_closed_native").ToArray();
void Need(bool value, string detail)
{
    if (!value) throw new InvalidDataException(detail);
}
(string name, string owner) Call(byte[] il, ref int cursor)
{
    Need(il[cursor++] == 0x28, "expected direct call");
    var token = MetadataTokens.EntityHandle(BinaryPrimitives.ReadInt32LittleEndian(il.AsSpan(cursor, 4)));
    cursor += 4;
    if (token.Kind == HandleKind.MethodDefinition)
    {
        var method = md.GetMethodDefinition((MethodDefinitionHandle)token);
        return (md.GetString(method.Name), md.GetString(md.GetTypeDefinition(method.GetDeclaringType()).Name));
    }
    Need(token.Kind == HandleKind.MemberReference, "unknown method reference");
    var member = md.GetMemberReference((MemberReferenceHandle)token);
    Need(member.Parent.Kind == HandleKind.TypeReference, "unexpected method owner identity");
    return (md.GetString(member.Name), md.GetString(md.GetTypeReference((TypeReferenceHandle)member.Parent).Name));
}
void Arg(byte[] il, ref int cursor, int expected)
{
    var op = il[cursor++];
    if (op == 0x0e) { Need(il[cursor++] == expected, "wrong short argument"); return; }
    if (op == 0xfe)
    {
        Need(il[cursor++] == 0x09, "wrong extended argument opcode");
        Need(BinaryPrimitives.ReadUInt16LittleEndian(il.AsSpan(cursor, 2)) == expected, "wrong argument");
        cursor += 2;
        return;
    }
    Need(op == 0x02 + expected, "wrong compact argument");
}
var body = pe.GetMethodBody(main.RelativeVirtualAddress);
var il = body.GetILBytes()!;
int pos = 0;
Need(il[pos] == 0x72, "missing initial source filename"); pos += 5;
var setFile = Call(il, ref pos);
Need(il[pos] == 0x72, "missing actual source location"); pos += 5;
Arg(il, ref pos, 0);
int initOffset = pos;
var initializer = Call(il, ref pos);
Need(body.ExceptionRegions.Any(r => r.TryOffset <= initOffset && initOffset + 5 <= r.TryOffset+r.TryLength), "init not protected by EH");
string[] calls = [];
int? groupedMask=null;
if (wrapped.Length == 1)
{
    Need(initializer.name == "__init_closed_native", "wrapper not invoked by actual Main");
    var actual = pe.GetMethodBody(wrapped[0].d.RelativeVirtualAddress).GetILBytes()!;
    int cur = 0; Arg(actual,ref cur,0); Arg(actual,ref cur,1);
    var list = new System.Collections.Generic.List<string>();
    while (cur < actual.Length && actual[cur] == 0x28)
    {
        var target = Call(actual, ref cur);
        Need(target.owner == "PySystem", "closed root owner is not runtime system");
        list.Add(target.name);
    }
    if(cur<actual.Length-1&&actual[cur]==0x20){
        cur++;groupedMask=BinaryPrimitives.ReadInt32LittleEndian(actual.AsSpan(cur,4));cur+=4;
        var target=Call(actual,ref cur);Need(target.owner=="PySystem"&&target.name=="FinishClosedNativeRegistrationPlan","actual grouped finish");
        list.Add(target.name);
    }
    Need(cur == actual.Length-1 && actual[cur] == 0x2a, "unexpected instructions after static calls");
    calls = list.ToArray();
}
else
{
    Need(wrapped.Length == 0 && initializer.owner == "PySystem"
        && initializer.name is "Initialize" or "InitializeCompiledBase", "default startup changed");
}
Console.WriteLine(JsonSerializer.Serialize(new { init = initializer.name, directCalls = calls, groupedMask, protectedInit = true }));

// 检查实际编译的PE指令与EH，而不是把编译计划当真实调用。
using System;
using System.Buffers.Binary;
using System.IO;
using System.Linq;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Text.Json;

using var pe = new PEReader(File.OpenRead(args[0]));
var md = pe.GetMetadataReader();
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
    Need(cur == actual.Length-1 && actual[cur] == 0x2a, "unexpected instructions after static calls");
    calls = list.ToArray();
}
else
{
    Need(wrapped.Length == 0 && initializer.owner == "PySystem"
        && initializer.name is "Initialize" or "InitializeCompiledBase", "default startup changed");
}
Console.WriteLine(JsonSerializer.Serialize(new { init = initializer.name, directCalls = calls, protectedInit = true }));

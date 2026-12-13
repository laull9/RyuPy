// 只解码本次实际交给 SDK 的 PE，不访问被查程序集的类型或执行器。
// 按指令边界解析；不能用元数据里声明过某个方法来冒充真实调用。
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text.Json;

var ops = typeof(OpCodes).GetFields(BindingFlags.Public | BindingFlags.Static)
    .Where(f => f.FieldType == typeof(OpCode)).Select(f => (OpCode)f.GetValue(null)!)
    .ToDictionary(op => unchecked((ushort)op.Value));
byte[] image = File.ReadAllBytes(args.Single());
using var pe = new PEReader(new MemoryStream(image));
var md = pe.GetMetadataReader();
var calls = new List<object>();
foreach (var handle in md.MethodDefinitions)
{
    var method = md.GetMethodDefinition(handle);
    if (method.RelativeVirtualAddress == 0) continue;
    var il = pe.GetMethodBody(method.RelativeVirtualAddress).GetILReader();
    var hits = new List<(int Index, string Name, string Sig)>();
    var code = new List<string>();
    var literals = new List<string>();
    while (il.RemainingBytes != 0)
    {
        int offset = il.Offset;
        ushort key = il.ReadByte();
        if (key == 0xfe) key = (ushort)(0xfe00 | il.ReadByte());
        var op = ops[key];
        int size = op.OperandType switch
        {
            OperandType.InlineNone => 0,
            OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar => 1,
            OperandType.InlineVar => 2,
            OperandType.InlineI8 or OperandType.InlineR => 8,
            OperandType.InlineSwitch => checked(4 * il.ReadInt32()),
            OperandType.InlineBrTarget or OperandType.InlineField or OperandType.InlineI
                or OperandType.InlineMethod or OperandType.InlineSig or OperandType.InlineString
                or OperandType.InlineTok or OperandType.InlineType or OperandType.ShortInlineR => 4,
            _ => throw new InvalidDataException(op.Name)
        };
        if (size < 0 || size > il.RemainingBytes) throw new InvalidDataException();
        string label = $"{offset}:{op.Name}";
        if (op == OpCodes.Ldstr)
        {
            var s = md.GetUserString(MetadataTokens.UserStringHandle(il.ReadInt32() & 0xffffff));
            if (s is "buy" or "o") { label += ":" + s; literals.Add(label); }
        }
        else if (op == OpCodes.Call || op == OpCodes.Callvirt)
        {
            var token = MetadataTokens.EntityHandle(il.ReadInt32());
            if (token.Kind == HandleKind.MemberReference)
            {
                var member = md.GetMemberReference((MemberReferenceHandle)token);
                var name = md.GetString(member.Name);
                label += ":" + name;
                if (name is "Compare" or "CompareValue" && member.Parent.Kind == HandleKind.TypeReference)
                {
                    var owner = md.GetTypeReference((TypeReferenceHandle)member.Parent);
                    if (md.GetString(owner.Namespace) == "RyuPy.Runtime" && md.GetString(owner.Name) == "PyOps"
                        && owner.ResolutionScope.Kind == HandleKind.AssemblyReference
                        && md.GetString(md.GetAssemblyReference((AssemblyReferenceHandle)owner.ResolutionScope).Name) == "RyuPy.Runtime")
                        hits.Add((code.Count, name, Convert.ToHexString(md.GetBlobBytes(member.Signature))));
                }
            }
        }
        else il.Offset += size;
        code.Add(label);
    }
    foreach (var (index, name, signature) in hits)
        calls.Add(new { caller = md.GetString(method.Name), name, signature, literals,
            context = code.GetRange(Math.Max(0, index - 10), Math.Min(code.Count, index + 5) - Math.Max(0, index - 10)) });
}
Console.WriteLine(JsonSerializer.Serialize(new
{
    sha256 = Convert.ToHexString(SHA256.HashData(image)).ToLowerInvariant(),
    assembly = md.GetString(md.GetAssemblyDefinition().Name), calls
}));

// 仅用 SDK 的 PEReader 读字节，不加载程序集。分支、EH 和发布站点分别验证。
// 不进行栈/类型证明，真实可执行性仍由随后原始、未改写的 JIT 启动器检验。
using System.Buffers.Binary;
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
var image = File.ReadAllBytes(args[0]);
var arm = args[1];
Require(arm is "on" or "off", "arm");
var result = Inspect(image);
Require(result.Methods > 0 && result.Clauses > 0 && result.Branches > 0, "empty report");
Console.Error.WriteLine(JsonSerializer.Serialize(result));
var kinds = result.Calls.Select(c => c.Kind).Order().ToArray();
var owners = result.Calls.Where(c => c.Owned).Select(c => c.Kind).Order().ToArray();
Require(arm == "on"
    ? kinds.SequenceEqual(new long[] { 16, 16, 16, 16, 17, 17, 18, 18, 19, 20 })
        && owners.SequenceEqual(new long[] { 16, 16, 18 })
    : kinds.Length == 0, "wrong cold publications");

// 只在真实的最后指令宽度覆盖旧读器所报差值时，才记录读器差异。保留全量证据。
var log = File.ReadAllText(args[2]);
var legacyPassed = log.Contains("test result: ok. 1 passed; 0 failed;");
Require(!legacyPassed || (arm == "on" && result.Tails.Count == 0), "legacy probe mismatch");
var tail = legacyPassed ? null : result.Tails.Single(t => t.LastWidth == 5 && t.LastBranch
    && (arm != "off" || (t.Last == 4361 && t.End == 4366))
    && log.Contains($"Resolve(IndexOutOfRange {{ kind: \"handler\", index: {t.End}, max: {t.OldMax} }})"));
Console.Error.WriteLine(JsonSerializer.Serialize(tail));
var negatives = new List<string>();
// 对两个独立内存副本分别改真实 EH 长度和最后分支目标；仅重读，不落盘、不加载。
if (tail is not null)
{
    var damaged = (byte[])image.Clone();
    if (tail.Wide)
        BinaryPrimitives.WriteInt32LittleEndian(damaged.AsSpan(tail.LengthField), tail.Length + 1);
    else
        damaged[tail.LengthField] = checked((byte)(tail.Length + 1));
    Deny(damaged, $"handler-end:{tail.Token}:{tail.End + 1}");
    var mid = (byte[])image.Clone();
    BinaryPrimitives.WriteInt32LittleEndian(mid.AsSpan(tail.Operand), tail.Last + 1 - tail.End);
    Deny(mid, $"branch:{tail.Token}:{tail.Last + 1}");
}
Console.WriteLine(JsonSerializer.Serialize(new {
    arm, sha256 = Convert.ToHexString(SHA256.HashData(image)).ToLowerInvariant(),
    result, tail, negatives
}));

void Deny(byte[] candidate, string expected)
{
    try { Inspect(candidate); }
    catch (InvalidDataException e) when (e.Message == expected)
    {
        negatives.Add(expected);
        return;
    }
    throw new InvalidDataException("mutation was not rejected: " + expected);
}

static void Require(bool ok, string detail)
{
    if (!ok) throw new InvalidDataException(detail);
}

Report Inspect(byte[] bytes)
{
    using var pe = new PEReader(new MemoryStream(bytes, writable: false));
    var md = pe.GetMetadataReader();
    var header = pe.PEHeaders.CorHeader ?? throw new InvalidDataException("missing CLI header");
    Require((header.Flags & CorFlags.NativeEntryPoint) == 0, "unmanaged entry");
    var entry = MetadataTokens.EntityHandle(header.EntryPointTokenOrRelativeVirtualAddress);
    Require(entry.Kind == HandleKind.MethodDefinition && !entry.IsNil, "missing method");
    var first = md.GetMethodDefinition((MethodDefinitionHandle)entry);
    Require(md.GetString(first.Name) == "Main" && first.RelativeVirtualAddress != 0
        && first.Attributes.HasFlag(MethodAttributes.Static), "wrong entry");
    var proof = new Report { Entry = header.EntryPointTokenOrRelativeVirtualAddress.ToString("X8") };
    foreach (var handle in md.MethodDefinitions)
    {
        var method = md.GetMethodDefinition(handle);
        if (method.RelativeVirtualAddress == 0) continue;
        var token = MetadataTokens.GetToken(handle).ToString("X8");
        var name = md.GetString(method.Name);
        var body = pe.GetMethodBody(method.RelativeVirtualAddress);
        var il = body.GetILReader();
        int end = il.Length;
        var starts = new HashSet<int>();
        var jumps = new List<int>();
        var instructions = new List<Op>();
        bool prefix = false;
        proof.Methods++;
        while (il.RemainingBytes != 0)
        {
            int at = il.Offset;
            if (!prefix) starts.Add(at);
            ushort opcode = il.ReadByte();
            if (opcode == 0xfe) opcode = (ushort)(0xfe00 | il.ReadByte());
            var op = ops[opcode];
            prefix = op.OpCodeType == OpCodeType.Prefix;
            string? owner = null, member = null, sig = null;
            long? literal = null;
            switch (op.OperandType)
            {
                case OperandType.InlineNone: break;
                case OperandType.ShortInlineI:
                case OperandType.ShortInlineVar: il.ReadByte(); break;
                case OperandType.InlineVar: il.ReadUInt16(); break;
                case OperandType.InlineI:
                case OperandType.InlineField:
                case OperandType.InlineSig:
                case OperandType.InlineString:
                case OperandType.InlineTok:
                case OperandType.InlineType:
                case OperandType.ShortInlineR: il.ReadInt32(); break;
                case OperandType.InlineI8:
                case OperandType.InlineR: literal = il.ReadInt64(); break;
                case OperandType.InlineBrTarget:
                case OperandType.ShortInlineBrTarget:
                    int delta = op.OperandType == OperandType.InlineBrTarget ? il.ReadInt32() : il.ReadSByte();
                    jumps.Add(checked(il.Offset + delta));
                    break;
                case OperandType.InlineSwitch:
                    int n = il.ReadInt32();
                    Require(n >= 0 && n <= il.RemainingBytes / 4, "switch");
                    int next = checked(il.Offset + 4 * n);
                    for (int i = 0; i < n; ++i) jumps.Add(checked(next + il.ReadInt32()));
                    break;
                case OperandType.InlineMethod:
                    var target = MetadataTokens.EntityHandle(il.ReadInt32());
                    if (target.Kind != HandleKind.MemberReference) break;
                    var m = md.GetMemberReference((MemberReferenceHandle)target);
                    member = md.GetString(m.Name);
                    sig = Convert.ToHexString(md.GetBlobBytes(m.Signature));
                    if (m.Parent.Kind != HandleKind.TypeReference) break;
                    var type = md.GetTypeReference((TypeReferenceHandle)m.Parent);
                    if (type.ResolutionScope.Kind == HandleKind.AssemblyReference
                        && md.GetString(md.GetAssemblyReference((AssemblyReferenceHandle)type.ResolutionScope).Name) == "RyuPy.Runtime"
                        && md.GetString(type.Namespace) == "RyuPy.Runtime")
                        owner = md.GetString(type.Name);
                    break;
                default: throw new InvalidDataException(op.Name);
            }
            if (member == "FunctionIntrospectionKind")
            {
                Require(op == OpCodes.Call && owner == "PyOps" && sig == "0002011C0A"
                    && instructions.Count >= 3 && !name.Contains("__init_functions"), "kind ABI");
                var ctor = instructions[^3];
                bool owned = ctor.Code == OpCodes.Call && ctor.Owner == "PyModuleInstances"
                    && ctor.Name == "CreateOwnedFunction";
                Require(owned || (ctor.Code == OpCodes.Newobj && ctor.Owner == "PyFunction" && ctor.Name == ".ctor"),
                    "non-canonical publication");
                Require(instructions[^2].Code == OpCodes.Dup && instructions[^1].Code == OpCodes.Ldc_I8
                    && instructions[^1].Value is >= 16 and <= 20, "bad kind transport");
                proof.Calls.Add(new(token, name, at, owned, instructions[^1].Value!.Value));
            }
            instructions.Add(new(at, op, owner, member, literal));
        }
        Require(!prefix && end > 0 && il.Offset == end, "bad IL boundary");
        foreach (var j in jumps) Require(starts.Contains(j), $"branch:{token}:{j}");
        proof.Branches += jumps.Count;
        var last = instructions[^1];
        foreach (var r in body.ExceptionRegions)
        {
            proof.Clauses++;
            var te = checked(r.TryOffset + r.TryLength);
            var he = checked(r.HandlerOffset + r.HandlerLength);
            Require(r.TryLength > 0 && starts.Contains(r.TryOffset) && (te == end || starts.Contains(te)), "try:" + token);
            Require(r.HandlerLength > 0 && starts.Contains(r.HandlerOffset), "handler-start:" + token);
            Require(he == end || starts.Contains(he), $"handler-end:{token}:{he}");
            Require(te <= r.HandlerOffset || he <= r.TryOffset, "overlap:" + token);
            if (r.Kind == ExceptionRegionKind.Filter)
                Require(starts.Contains(r.FilterOffset) && r.FilterOffset < r.HandlerOffset, "filter:" + token);
            if (he != end || end - last.Offset <= 1) continue;
            Require(pe.PEHeaders.TryGetDirectoryOffset(new DirectoryEntry(method.RelativeVirtualAddress, 1), out int offset),
                "RVA");
            Require((bytes[offset] & 3) == 3, "fat method required for EH");
            int code = checked(offset + (bytes[offset + 1] >> 4) * 4);
            Require(bytes.AsSpan(code, end).SequenceEqual(body.GetILBytes()), "raw body mismatch");
            var field = LengthField(bytes, (code + end + 3) & ~3, r.HandlerOffset, r.HandlerLength);
            proof.Tails.Add(new(token, name, end, last.Offset, last.Code.Name!, end - last.Offset,
                last.Code.OperandType == OperandType.InlineBrTarget, last.Offset + 1, r.HandlerOffset,
                r.HandlerLength, field.At, field.Wide, code + last.Offset + 1));
        }
    }
    return proof;
}

// 从原始 EH 节读取相同的 handler offset/length，独立定位待改长度字节；不写原 PE。
static (int At, bool Wide) LengthField(byte[] bytes, int section, int start, int length)
{
    var found = new List<(int, bool)>();
    while (true)
    {
        byte flags = bytes[section];
        bool wide = (flags & 64) != 0;
        int size = wide ? BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(section)) >>> 8 : bytes[section + 1];
        int width = wide ? 24 : 12;
        Require((flags & 63) == 1 && size >= 4 && (size - 4) % width == 0, "unexpected EH section");
        for (int i = section + 4; i < section + size; i += width)
        {
            int h = wide ? BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i + 12))
                : BinaryPrimitives.ReadUInt16LittleEndian(bytes.AsSpan(i + 5));
            int len = wide ? BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i + 16)) : bytes[i + 7];
            if (h == start && len == length) found.Add((i + (wide ? 16 : 7), wide));
        }
        if ((flags & 128) == 0) return found.First();
        section = checked(section + size + 3) & ~3;
    }
}

record Op(int Offset, OpCode Code, string? Owner, string? Name, long? Value);
record Publication(string Token, string Method, int At, bool Owned, long Kind);
record Tail(string Token, string Method, int End, int Last, string Opcode, int LastWidth,
    bool LastBranch, int OldMax, int Handler, int Length, int LengthField, bool Wide, int Operand);
class Report
{
    public required string Entry { get; init; }
    public int Methods { get; set; }
    public int Branches { get; set; }
    public int Clauses { get; set; }
    public List<Publication> Calls { get; } = [];
    public List<Tail> Tails { get; } = [];
}

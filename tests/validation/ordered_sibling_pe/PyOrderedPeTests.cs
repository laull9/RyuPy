// 真实 PE 的原始 MemberRef、方法参数与声明、模块注册和调用点；不执行被审计的字节。
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

public partial class PyTraceStateArtifactTests
{
    private const string OrderedKey =
        "M:RyuPy.Runtime.PyModuleInstances:ImportOrderedSibling:150:[0;0;2](Object,String)->Void:";
    private const string OrderedTarget =
        "RyuPy.Runtime.PyModuleInstances::ImportOrderedSibling[0;0;2](Object,String)->Void";
    private const string OrderedName = "ImportOrderedSibling";
    private const string RegisterTarget = "RyuPy.Runtime.PyModules::RegisterInstanceSourceLocated[";

    [Fact]
    public void OrderedPublicSignatureIsExactAndUnique()
    {
        string[] abi = PublicAbi(typeof(PyModuleInstances).Assembly.Location);
        AssertPublishedAbiSignatures(abi);
        static bool Exact(IEnumerable<string> records) =>
            records.Where(s => s.Contains(":" + OrderedName + ":", StringComparison.Ordinal))
                .SequenceEqual(new[] { OrderedKey });
        Assert.True(Exact(abi));
        Assert.False(Exact([]));
        Assert.False(Exact([OrderedKey, OrderedKey]));
        foreach (string changed in new[] {
            OrderedKey.Replace("PyModuleInstances", "Other", StringComparison.Ordinal),
            OrderedKey.Replace(":150:", ":134:", StringComparison.Ordinal),
            OrderedKey.Replace("Object,String", "String,Object", StringComparison.Ordinal),
            OrderedKey.Replace("Void", "Object", StringComparison.Ordinal),
            OrderedKey.Replace("Object,String", "Object", StringComparison.Ordinal) })
        {
            Assert.False(Exact([changed]));
            Assert.False(Exact([OrderedKey, changed]));
        }
    }

    private record OrderedCall(int Receiver, int Operand, int Method, int Delegate, int Literal);
    private static void Need(bool ok, string reason)
    {
        if (!ok) throw new InvalidDataException(reason);
    }

    private static List<OrderedCall> AuditOrdered(byte[] image, string scenario)
    {
        using var stream = new MemoryStream(image, writable: false);
        using var pe = new PEReader(stream);
        var r = pe.GetMetadataReader();
        var names = new Signatures();
        bool control = scenario == "ordinary";
        Need(r.GetString(r.GetAssemblyDefinition().Name) == scenario, "程序集身份");
        var refs = r.MemberReferences.Where(h => r.GetString(r.GetMemberReference(h).Name) == OrderedName).ToArray();
        Need(refs.Length == (control ? 0 : 1), "MemberRef 数量");
        Need(!r.MethodDefinitions.Any(h => r.GetString(r.GetMethodDefinition(h).Name) == OrderedName), "禁止本地同名方法");
        int target = 0;
        if (!control)
        {
            var member = r.GetMemberReference(refs[0]);
            Need(member.Parent.Kind == HandleKind.TypeReference && member.GetKind() == MemberReferenceKind.Method
                && Resolve(r, refs[0], names) == OrderedTarget
                && r.GetBlobBytes(member.Signature).SequenceEqual(new byte[] { 0, 2, 1, 0x1c, 0x0e }),
                "ABI 不是 static void (object,string)");
            var owner = r.GetTypeReference((TypeReferenceHandle)member.Parent);
            Need(owner.ResolutionScope.Kind == HandleKind.AssemblyReference, "必须直接引用运行时");
            var assembly = r.GetAssemblyReference((AssemblyReferenceHandle)owner.ResolutionScope);
            Need(r.GetString(assembly.Name) == "RyuPy.Runtime" && assembly.Version == new Version(1, 0, 0, 0)
                && r.GetBlobBytes(assembly.PublicKeyOrToken).Length == 0 && r.GetString(assembly.Culture).Length == 0, "外部程序集不匹配");
            target = MetadataTokens.GetToken(refs[0]);
        }

        var registered = new Dictionary<int, (string Module, int Position)>();
        var observed = new List<(int Owner, int Receiver, int Operand, int Method, int Literal, string Member)>();
        foreach (var handle in r.MethodDefinitions)
        {
            var method = r.GetMethodDefinition(handle);
            int rva = method.RelativeVirtualAddress;
            if (rva == 0) continue;
            var body = pe.GetMethodBody(rva);
            var il = body.GetILBytes()!;
            var ops = DecodeTraceInstructions(il, r, names);
            var section = pe.PEHeaders.SectionHeaders.Single(h => rva >= h.VirtualAddress && rva < h.VirtualAddress + h.SizeOfRawData);
            int start = rva - section.VirtualAddress + section.PointerToRawData;
            int code = start + ((image[start] & 3) == 2 ? 1 : (image[start + 1] >> 4) * 4);
            Need(image.AsSpan(code, il.Length).SequenceEqual(il), "方法体定位");
            string Literal(int i)
            {
                Need(i >= 0 && ops[i].Op == "ldstr", "实参必须是常量字符串");
                int token = BitConverter.ToInt32(il, ops[i].Offset + 1);
                Need((token >> 24) == 0x70, "无效用户字符串 token");
                return r.GetUserString(MetadataTokens.UserStringHandle(token & 0xffffff));
            }
            for (int i = 0; i < ops.Length; i++)
            {
                var op = ops[i];
                string resolved = op.Target ?? "";
                if (resolved.StartsWith(RegisterTarget, StringComparison.Ordinal))
                {
                    Need(i >= 9 && op.Op == "call" && ops[i - 1].Op == "newobj" && ops[i - 2].Op == "ldftn"
                        && ops[i - 3].Op == "ldnull", "实例注册形态");
                    string origin = Literal(i - 5);
                    Need(Path.IsPathFullyQualified(origin) && Path.GetFileName(origin) == Literal(i - 7)
                        && !File.Exists(origin) && !Directory.Exists(Path.GetDirectoryName(origin)),
                        "受测位置不是已删除的真实源码");
                    int pos = ops[i - 2].Offset + 2;
                    int token = BitConverter.ToInt32(il, pos);
                    Need((token >> 24) == 6 && registered.TryAdd(token, (Literal(i - 9), code + pos)), "注册方法复用");
                }
                Need(!resolved.Contains("::ImportStar[", StringComparison.Ordinal), "意外的 Legacy 调用");
                if (!resolved.Contains("::" + OrderedName, StringComparison.Ordinal)) continue;
                Need(!control && resolved == OrderedTarget && op.Op == "call" && i >= 2
                    && BitConverter.ToInt32(il, op.Offset + 1) == target, "非直接真实调用");
                Need(ops[i - 2].Op == "ldarg.0" && ops[i - 1].Op == "ldstr", "实参不是规范接收者或成员");
                Need((method.Attributes & MethodAttributes.Static) != 0
                    && r.GetBlobBytes(method.Signature).SequenceEqual(new byte[] { 0, 1, 1, 0x1c })
                    && Resolve(r, method.GetDeclaringType(), names) == "RyuPy.Generated.Module",
                    "调用方法必须是模块初始化委托");
                Need(!ops.Any(o => o.Op.StartsWith("starg", StringComparison.Ordinal)
                    || o.Op.StartsWith("ldarga", StringComparison.Ordinal)
                    || o.Op == "switch"
                    || o.Integer is { } to && (o.Op.StartsWith('b') || o.Op.StartsWith("leave", StringComparison.Ordinal))
                        && (to == ops[i - 1].Offset || to == op.Offset)), "接收者逃逸或分支落在参数中间");
                observed.Add((MetadataTokens.GetToken(handle), code + ops[i - 2].Offset,
                    code + ops[i - 1].Offset + 1, code + op.Offset + 1,
                    BitConverter.ToInt32(il, ops[i - 1].Offset + 1), Literal(i - 1)));
            }
        }

        string[] want = control ? [] : scenario == "repeat"
            ? ["pkg:core", "pkg.core:left", "pkg.core:last", "pkg.core:left"]
            : ["pkg:core", "pkg.core:left", "pkg.core:last"];
        string[] modules = control ? ["pkg"] : ["pkg", "pkg.core", "pkg.left", "pkg.last"];
        Need(registered.Values.Select(v => v.Module).Order(StringComparer.Ordinal).SequenceEqual(modules),
            "实例注册模块集合");
        Need(observed.All(o => registered.ContainsKey(o.Owner)) && observed
            .Select(o => registered[o.Owner].Module + ":" + o.Member).SequenceEqual(want), "实际调用者、成员或次序");
        return observed.Select(o => new OrderedCall(o.Receiver, o.Operand, o.Method,
            registered[o.Owner].Position, o.Literal)).ToList();
    }

    [Fact]
    public void OrderedGeneratedImagesAndMutations()
    {
        var root = Environment.GetEnvironmentVariable("ORDERED_PE_OUTPUT") ?? throw new InvalidOperationException("缺少试验 PE");
        foreach (string scenario in new[] { "ordinary", "positive", "repeat", "absent", "hook" })
        {
            byte[] image = File.ReadAllBytes(Path.Combine(root, scenario + ".dll"));
            var edges = AuditOrdered(image, scenario);
            if (scenario != "positive") continue;
            void Reject(int offset, byte[] bytes)
            {
                var copy = (byte[])image.Clone();
                bytes.CopyTo(copy, offset);
                Assert.False(copy.SequenceEqual(image));
                Assert.Throws<InvalidDataException>(() => AuditOrdered(copy, scenario));
            }
            Reject(edges[0].Receiver, [0x14]); // ldnull 替换 ldarg.0
            Reject(edges[0].Operand, BitConverter.GetBytes(edges[1].Literal));
            Reject(edges[1].Method - 1, [0x6f]); // callvirt 不允许
            Reject(edges[0].Delegate, image.AsSpan(edges[1].Delegate, 4).ToArray());
            AuditOrdered(image, scenario);
        }
    }
}

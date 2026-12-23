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

    private record OrderedCall(int Receiver, int Operand, int Method, int Delegate, int Literal, int Parent, EntryOffsets Entry);
    private static void Need(bool ok, string reason)
    {
        if (!ok) throw new InvalidDataException(reason);
    }

    private record EntryOffsets(int ParameterKind, int FrameworkToken);

    // types.rs 的 Dynamic 形参是 class [System.Runtime]System.Object；
    // 与外部 helper 的 object（0x1c）不同。按生成类真实 extends 锁同一个 TypeRef。
    private static EntryOffsets AuditEntry(PEReader pe, byte[] image, MetadataReader r,
        MethodDefinitionHandle handle, Signatures names, TextWriter? evidence)
    {
        var method = r.GetMethodDefinition(handle);
        var owner = method.GetDeclaringType();
        var parent = r.GetTypeDefinition(owner);
        byte[] signature = r.GetBlobBytes(method.Signature);
        string description = $"0x{MetadataTokens.GetToken(handle):X8} {Resolve(r, handle, names)} " +
            $"attributes={method.Attributes} sig={Convert.ToHexString(signature)}";
        evidence?.WriteLine(description);
        Need((method.Attributes & MethodAttributes.Static) != 0 && method.GetGenericParameters().Count == 0
            && Resolve(r, owner, names) == "RyuPy.Generated.Module"
            && parent.BaseType.Kind == HandleKind.TypeReference, $"模块委托定义: {description}");
        var objectHandle = (TypeReferenceHandle)parent.BaseType;
        var objectRef = r.GetTypeReference(objectHandle);
        Need(r.GetString(objectRef.Namespace) == "System" && r.GetString(objectRef.Name) == "Object"
            && objectRef.ResolutionScope.Kind == HandleKind.AssemblyReference, "模块基类必须直连 System.Object");
        var framework = r.GetAssemblyReference((AssemblyReferenceHandle)objectRef.ResolutionScope);
        byte[] token = r.GetBlobBytes(framework.PublicKeyOrToken);
        string identity = $"{r.GetString(framework.Name)} {framework.Version} {Convert.ToHexString(token)}";
        evidence?.WriteLine($"  extends=0x{MetadataTokens.GetToken(objectHandle):X8} System.Object scope={identity}");
        Need(r.GetString(framework.Name) == "System.Runtime" && framework.Version == new Version(10, 0, 0, 0)
            && framework.Flags == 0 && r.GetString(framework.Culture).Length == 0
            && token.SequenceEqual(new byte[] { 0xb0, 0x3f, 0x5f, 0x7f, 0x11, 0xd5, 0x0a, 0x3a }),
            $"框架身份: {identity}");

        var expected = new BlobBuilder();
        expected.WriteBytes(new byte[] { 0, 1, 1, 0x12 }); // static, 1, void, class
        expected.WriteCompressedInteger((MetadataTokens.GetRowNumber(objectHandle) << 2) | 1);
        Need(signature.SequenceEqual(expected.ToArray()), $"模块委托参数: {description}");

        int Data(BlobHandle blob, byte[] value)
        {
            int start = pe.PEHeaders.MetadataStartOffset + r.GetHeapMetadataOffset(HeapIndex.Blob)
                + MetadataTokens.GetHeapOffset(blob);
            Need(value.Length < 128 && image[start] == value.Length
                && image.AsSpan(start + 1, value.Length).SequenceEqual(value), "短 Blob 定位");
            return start + 1;
        }
        return new EntryOffsets(Data(method.Signature, signature) + 3, Data(framework.PublicKeyOrToken, token));
    }

    // driver/modules.rs 先插入口，其余按 BTreeMap 键序登记。这里不是 Python 正文调用序。
    private static void CheckRegistration(bool control, List<(string Name, string Parent, string File, bool Package)> actual)
    {
        (string Name, string Parent, string File, bool Package)[] expected = [
            ("__main__", "", "main.py", false), ("pkg", "pkg", "__init__.py", true),
            ("pkg.core", "pkg", "core.py", false), ("pkg.last", "pkg", "last.py", false),
            ("pkg.left", "pkg", "left.py", false)
        ];
        Need(actual.SequenceEqual(control ? expected[..2] : expected),
            "模块登记或包身份错误: " + string.Join("; ", actual));
    }

    private static List<OrderedCall> AuditOrdered(byte[] image, string scenario, TextWriter? evidence = null)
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
            evidence?.WriteLine($"helper=0x{target:X8} {Resolve(r, refs[0], names)} sig={Convert.ToHexString(r.GetBlobBytes(member.Signature))}");
        }

        var registered = new Dictionary<int, (string Module, int Position, int Parent, EntryOffsets Entry)>();
        var registry = new List<(string Name, string Parent, string File, bool Package)>();
        string? sourceRoot = null;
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
            bool Flag(int index) => ops[index].Op switch
            {
                "ldc.i4.0" => false, "ldc.i4.1" => true,
                "ldc.i4" or "ldc.i4.s" when ops[index].Integer is 0 or 1 => ops[index].Integer == 1,
                _ => throw new InvalidDataException("包标记不是精确的布尔常量"),
            };
            for (int i = 0; i < ops.Length; i++)
            {
                var op = ops[i];
                string resolved = op.Target ?? "";
                if (resolved.StartsWith("RyuPy.Runtime.PyModules::Register", StringComparison.Ordinal))
                {
                    bool legacy = resolved.StartsWith("RyuPy.Runtime.PyModules::RegisterSourceLocated[", StringComparison.Ordinal);
                    Need(legacy || resolved.StartsWith(RegisterTarget, StringComparison.Ordinal), "意外的注册入口");
                    int at = i - (legacy ? 16 : 9);
                    Need(at >= 0 && op.Op == "call" && ops[i - 1].Op == "newobj" && ops[i - 2].Op == "ldftn"
                        && ops[i - 3].Op == "ldnull", "模块注册形态");
                    string module = Literal(at), parentName = Literal(at + 1), file = Literal(at + 2), origin = Literal(at + 4);
                    bool package = Flag(at + (legacy ? 6 : 5));
                    evidence?.WriteLine($"source {module} parent={parentName} file={file} package={package} legacy={legacy} path={origin}");
                    Need(legacy == (registry.Count == 0) && (!legacy || Flag(at + 5)), "仅入口使用旧槽且文件由全局提供");
                    if (legacy) sourceRoot = Path.GetDirectoryName(origin);
                    Need(ops[at + 3].Op == "ldc.i8" && ops[at + 3].Integer == 1
                        && sourceRoot is not null && Path.IsPathFullyQualified(origin)
                        && origin == Path.Combine(legacy ? sourceRoot : Path.Combine(sourceRoot, "pkg"), file)
                        && !File.Exists(origin) && !Directory.Exists(Path.GetDirectoryName(origin)),
                        "受测位置不是已删除的同根真实源码");
                    registry.Add((module, parentName, file, package));
                    if (legacy) continue;
                    int pos = ops[i - 2].Offset + 2;
                    int token = BitConverter.ToInt32(il, pos);
                    evidence?.WriteLine($"register {module} -> 0x{token:X8}");
                    Need((token >> 24) == 6 && (token & 0xffffff) is > 0
                        && (token & 0xffffff) <= r.MethodDefinitions.Count, "注册方法必须是有效 MethodDef");
                    var entry = AuditEntry(pe, image, r, (MethodDefinitionHandle)MetadataTokens.EntityHandle(token), names, evidence);
                    Need(registered.TryAdd(token, (module, code + pos, code + ops[at + 1].Offset + 1, entry)), "注册方法复用");
                }
                Need(!resolved.Contains("::ImportStar[", StringComparison.Ordinal), "意外的 Legacy 调用");
                if (!resolved.Contains("::" + OrderedName, StringComparison.Ordinal)) continue;
                Need(!control && resolved == OrderedTarget && op.Op == "call" && i >= 2
                    && BitConverter.ToInt32(il, op.Offset + 1) == target, "非直接真实调用");
                Need(ops[i - 2].Op == "ldarg.0" && ops[i - 1].Op == "ldstr", "实参不是规范接收者或成员");
                // 扫描完整程序集后按实际注册的 MethodDef token 关联；绝不凭方法名称推断。
                evidence?.WriteLine($"call 0x{MetadataTokens.GetToken(handle):X8} IL_{op.Offset:X4} arg0 {Literal(i - 1)}");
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
        CheckRegistration(control, registry);
        // 下面按真实 MethodDef 和 IL 顺序核对。绝不排序：left 必须先于 last。
        Need(observed.All(o => registered.ContainsKey(o.Owner)) && observed
            .Select(o => registered[o.Owner].Module + ":" + o.Member).SequenceEqual(want), "实际调用者、成员或次序");
        return observed.Select(o => new OrderedCall(o.Receiver, o.Operand, o.Method,
            registered[o.Owner].Position, o.Literal, registered[o.Owner].Parent, registered[o.Owner].Entry)).ToList();
    }

    [Fact]
    public void OrderedGeneratedImagesAndMutations()
    {
        var root = Environment.GetEnvironmentVariable("ORDERED_PE_OUTPUT") ?? throw new InvalidOperationException("缺少试验 PE");
        string folder = Path.Combine(Path.GetDirectoryName(root)!, "ordered-evidence");
        using var evidence = new StreamWriter(Path.Combine(folder, "metadata.log")) { AutoFlush = true };
        foreach (string scenario in new[] { "ordinary", "positive", "repeat", "absent", "hook" })
        {
            byte[] image = File.ReadAllBytes(Path.Combine(root, scenario + ".dll"));
            evidence.WriteLine($"{scenario} sha256={Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(image))}");
            var edges = AuditOrdered(image, scenario, evidence);
            if (scenario != "positive") continue;
            void Reject(int offset, byte[] bytes, string expected)
            {
                var copy = (byte[])image.Clone();
                bytes.CopyTo(copy, offset);
                Assert.False(copy.SequenceEqual(image));
                var error = Assert.Throws<InvalidDataException>(() => AuditOrdered(copy, scenario));
                Assert.StartsWith(expected, error.Message, StringComparison.Ordinal);
                evidence.WriteLine($"reject 0x{offset:X} {error.Message}");
            }
            Reject(edges[0].Receiver, [0x14], "实参不是规范接收者或成员"); // ldnull 替换 ldarg.0
            Reject(edges[0].Operand, BitConverter.GetBytes(edges[1].Literal), "实际调用者、成员或次序");
            Reject(edges[1].Method - 1, [0x6f], "非直接真实调用"); // callvirt 不允许
            Reject(edges[0].Parent, BitConverter.GetBytes(edges[1].Literal), "模块登记或包身份错误");
            Reject(edges[0].Delegate, image.AsSpan(edges[1].Delegate, 4).ToArray(), "注册方法复用");
            Reject(edges[0].Entry.ParameterKind, [0x11], "模块委托参数"); // 同名 TypeRef 的 valuetype
            Reject(edges[0].Entry.FrameworkToken, [0xb1], "框架身份"); // 同名错误公钥
            AuditOrdered(image, scenario);
        }
    }
}

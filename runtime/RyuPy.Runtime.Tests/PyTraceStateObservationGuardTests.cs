// 真实 PE 中的共享观察拒绝边界只允许原 Enabled 读能力，不返回permit，不引入额外状态读写。
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;

namespace RyuPy.Runtime.Tests;

public partial class PyTraceStateArtifactTests
{
    private const string ObservationGuardSource =
        "RyuPy.Runtime.PyTracebackModule::RequireObservationAllowed[0;0;0]()->Void";
    private const string ObservationEnabled =
        "RyuPy.Runtime.PyTraceProduct::get_Enabled[0;0;0]()->Boolean";
    private const string ObservationGuardFailure = "观察拒绝边界结构：";
    private static readonly string[] ObservationCallers =
    [
        "RyuPy.Runtime.PyTracebackModule::Parts[0;0;2](Object,Object)->String[]",
        "RyuPy.Runtime.PySystem::ReadNativeExceptionInfo[0;0;0]()->RyuPy.Runtime.PyTuple"
    ];

    private static void CheckObservationGuard(IReadOnlyList<TraceBody> bodies, List<string> violations)
    {
        void Need(bool valid, string reason)
        {
            if (!valid) violations.Add(ObservationGuardFailure + reason);
        }
        var matches = bodies.Where(b => b.Source == ObservationGuardSource).ToArray();
        Need(matches.Length == 1, "完整 void 拒绝签名必须唯一存在");
        if (matches.Length == 1)
        {
            var body = matches[0];
            Need(body.Owner == "RyuPy.Runtime.PyTracebackModule"
                && (body.Attributes & (int)MethodAttributes.MemberAccessMask) == (int)MethodAttributes.Assembly
                && (body.Attributes & (int)MethodAttributes.Static) != 0, "仅 internal static void");
            Need(body.Regions.Length == 0, "拒绝边界不得有EH");
            var raw = body.Instructions;
            var il = raw.Where(i => i.Op != "nop").ToArray();
            // Debug 可暂存同一次 Enabled 读取到一个局部 bool；不允许其它局部/字段读写或重算。
            if (il.Length == 8 && il[1].Op == "stloc.0" && il[2].Op == "ldloc.0")
                il = il.Take(1).Concat(il.Skip(3)).ToArray();
            bool shape = il.Length == 6
                && il[0].Op == "call" && il[0].Target == ObservationEnabled
                && il[1].Op is "brfalse" or "brfalse.s"
                && il[2].Op == "ldstr"
                && il[3].Op == "newobj"
                && il[3].Target == "RyuPy.Runtime.PyNotImplementedError::.ctor[32;0;1](String)->Void"
                && il[4].Op == "throw" && il[5].Op == "ret";
            Need(shape, "仅 Enabled→false分支返回/true构造NI并throw，不得有其它操作");
            if (shape)
            {
                long? target = il[1].Integer;
                bool returnsOnlyIfDisabled = target.HasValue && raw.Any(i => i.Offset == target.Value)
                    && raw.FirstOrDefault(i => i.Offset >= target.Value && i.Op != "nop")?.Offset == il[5].Offset;
                Need(returnsOnlyIfDisabled, "仅 Enabled=false 可到达 void ret");
            }
        }
        foreach (string source in ObservationCallers)
        {
            var callers = bodies.Where(b => b.Source == source).ToArray();
            Need(callers.Length == 1, "缺少原/新观察入口 " + source);
            if (callers.Length != 1) continue;
            var il = callers[0].Instructions.Where(i => i.Op != "nop").ToArray();
            Need(il.Length > 0 && il[0].Op == "call" && il[0].Target == ObservationGuardSource
                && il.Count(i => i.Op == "call" && i.Target == ObservationGuardSource) == 1,
                "必须先调用共享拒绝边界且仅一次 " + source);
        }
    }

    [Fact]
    public void ActualPeRejectsObservationGuardInversionAndDirectCallerBypasses()
    {
        string candidate = Candidate();
        AssertCandidatePe(candidate, "candidate-pe-before-observation-guard-mutation.json");
        byte[] original = File.ReadAllBytes(candidate);
        using var stream = new MemoryStream(original, writable: false);
        using var pe = new PEReader(stream); var metadata = pe.GetMetadataReader(); var names = new Signatures();
        var enabled = metadata.MethodDefinitions.Single(h => Resolve(metadata, h, names) == ObservationEnabled);
        int BaseOffset(string source, out TraceInstruction[] il)
        {
            var handle = metadata.MethodDefinitions.Single(h => Resolve(metadata, h, names) == source);
            var method = metadata.GetMethodDefinition(handle); var body = pe.GetMethodBody(method.RelativeVirtualAddress);
            il = DecodeTraceInstructions(body.GetILBytes()!, metadata, names);
            var section = pe.PEHeaders.SectionHeaders.Single(s => method.RelativeVirtualAddress >= s.VirtualAddress
                && method.RelativeVirtualAddress < s.VirtualAddress + Math.Max(s.VirtualSize, s.SizeOfRawData));
            int start = section.PointerToRawData + method.RelativeVirtualAddress - section.VirtualAddress;
            int header = (original[start] & 3) == 2 ? 1 : (BitConverter.ToUInt16(original, start) >> 12) * 4;
            return start + header;
        }
        string originalSha = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(original));
        void Reject(byte[] changed, string name, Predicate<string> predicate)
        {
            Assert.False(original.SequenceEqual(changed));
            string path = Path.GetTempFileName();
            try
            {
                File.WriteAllBytes(path, changed);
                var audit = ScanV1(path);
                Evidence("observation-guard-" + name + ".json", new { originalSha,
                    mutatedSha256 = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(changed)),
                    phase = "read-only-mutant", mutationStarted = true, audit.Violations });
                Assert.Contains(audit.Violations, predicate);
            }
            finally { File.Delete(path); }
        }
        int guardStart = BaseOffset(ObservationGuardSource, out var guard);
        Evidence("observation-guard-original.json", new { originalSha, source = ObservationGuardSource,
            instructions = guard, phase = "original-candidate", mutationStarted = false });
        var branch = guard.Single(i => i.Op is "brfalse" or "brfalse.s");
        int branchOffset = guardStart + branch.Offset;
        byte[] inverted = (byte[])original.Clone();
        Assert.Contains(original[branchOffset], new byte[] { 0x2c, 0x39 });
        inverted[branchOffset] = (byte)(original[branchOffset] + 1);
        Reject(inverted, "inverted", v => v.StartsWith(ObservationGuardFailure, StringComparison.Ordinal));

        foreach (string caller in ObservationCallers)
        {
            int start = BaseOffset(caller, out var il);
            var instruction = il.Single(i => i.Op == "call" && i.Target == ObservationGuardSource);
            int offset = start + instruction.Offset;
            byte[] bypass = (byte[])original.Clone();
            Assert.Equal(0x28, original[offset]);
            // 只变直接call的MethodDef；变异PE永不加载或执行。
            BitConverter.GetBytes(MetadataTokens.GetToken(enabled)).CopyTo(bypass, offset + 1);
            Reject(bypass, caller.Contains("PySystem", StringComparison.Ordinal) ? "sys-direct" : "parts-direct",
                v => v.Contains(caller, StringComparison.Ordinal) && v.Contains(ObservationEnabled, StringComparison.Ordinal));
        }
    }
}

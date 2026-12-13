// 只核对诊断探针的帧归属；手工载体并非原库编译成功。
#if CIL_ENTRY_PROBE
using System.Text.Json;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class CilEntryProbeTests
{
    private static JsonElement Read(object? origin, string file = "m.py")
    {
        long depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin(file, "mutable", origin!);
            using var stream = new MemoryStream();
            CilEntryProbe.Write(stream, PyTraceback.CallerSource(1), 91);
            using var doc = JsonDocument.Parse(stream.ToArray());
            return doc.RootElement.Clone();
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    [Fact]
    public void SourceIdentitySurvivesPublicRebinding()
    {
        var code = PyTraceback.CreateCodeSource("a.b", "m.py", _ => throw new InvalidOperationException());
        var signature = PySignature.Create("invoke", [], [], []);
        PyOps.FunctionDefinitionWithSource(signature, "A.invoke", 70, code);
        var fn = new PyFunction("invoke", signature, (_, _, _, _) => PyNone.Instance, []);
        PyOps.FunctionModule(fn, "different");
        PyFunctionDefinition.SetQualname(fn, "B.invoke");
        foreach (var row in new[] { Read(fn), Read(signature) })
        {
            Assert.Equal("function", row.GetProperty("kind").GetString());
            Assert.Equal("a.b", row.GetProperty("module").GetString());
            Assert.Equal("A.invoke", row.GetProperty("qualname").GetString());
            Assert.Equal(70, row.GetProperty("first_line").GetInt32());
            Assert.Equal(91, row.GetProperty("statement").GetInt32());
        }
        Assert.Equal("module", Read(PyTraceback.CreateModuleExecutionSourceWithCode(code, null)).GetProperty("kind").GetString());
        Assert.Throws<PyRuntimeError>(() => Read(fn, "other.py"));
    }

    [Fact]
    public void MissingOrSyntheticMetadataCannotProveFunctionExecution()
    {
        var code = PyTraceback.CreateCodeSource("a", "m.py", _ => "a");
        var signature = PySignature.Create("invoke", [], [], []);
        PyOps.FunctionDefinitionWithSource(signature, null, 0, code);
        foreach (var row in new[] { Read(signature), Read(null), Read(PyTraceback.CreateModuleExecutionSource("a")) })
        {
            Assert.Equal("unknown", row.GetProperty("kind").GetString());
            Assert.Equal(JsonValueKind.Null, row.GetProperty("qualname").ValueKind);
        }
    }
}
#endif

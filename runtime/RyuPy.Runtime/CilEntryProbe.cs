// 仅供隔离诊断构建：记录有编译来源的首个执行行；不是完整执行覆盖率或防篡改审计。
#if CIL_ENTRY_PROBE
using System;
using System.IO;
using System.Text.Json;

namespace RyuPy.Runtime;

internal static class CilEntryProbe
{
    private static readonly string? Path = Environment.GetEnvironmentVariable("RYUPY_TEST_CIL_ENTRIES");
    private static FileStream? _output;

#if NATIVE_FROZEN_FORWARD
    // 此事件只表示进入 C# 固定转发 thunk 的调用点，不计入用户 CIL 入口。
    internal static void Frozen(string unit, string name, string target)
    {
        if (string.IsNullOrEmpty(Path)) return;
        _output ??= new FileStream(Path, FileMode.CreateNew, FileAccess.Write, FileShare.Read);
        using var json = new Utf8JsonWriter(_output);
        json.WriteStartObject();
        json.WriteString("kind", "native-template");
        json.WriteString("module", unit);
        json.WriteString("function", name);
        json.WriteString("target", target);
        json.WriteEndObject();
        json.Flush();
        _output.WriteByte((byte)'\n');
        _output.Flush();
    }
#endif

    internal static void Observe(int line)
    {
        if (string.IsNullOrEmpty(Path)) return;
        _output ??= new FileStream(Path, FileMode.CreateNew, FileAccess.Write, FileShare.Read);
        Write(_output, PyTraceback.CallerSource(1), line);
    }

    // 真实来源与帧文件的一致性已由 CallerSource 核对；未知帧不猜测文件、函数或模块名。
    internal static void Write(Stream output, PyCallerSource caller, int line)
    {
        using var json = new Utf8JsonWriter(output);
        json.WriteStartObject();
        string? name = null;
        long first = 0;
        if (caller.Code is not null)
        {
            if (caller.Origin is ModuleExecutionSource) name = "<module>";
            else if (caller.Origin is PyFunction function)
                (name, first) = PyFunctionDefinition.ProbeLocation(function.Signature);
            else if (caller.Origin is PySignature signature)
                (name, first) = PyFunctionDefinition.ProbeLocation(signature);
        }
        json.WriteString("kind", name is null ? "unknown" : caller.Origin is ModuleExecutionSource ? "module" : "function");
        json.WriteString("module", caller.Code?.InitialName);
        json.WriteString("file", caller.Code?.File);
        json.WriteString("qualname", name);
        json.WriteNumber("first_line", first);
        json.WriteNumber("statement", line);
        json.WriteEndObject();
        json.Flush();
        output.WriteByte((byte)'\n');
        output.Flush();
    }
}
#endif

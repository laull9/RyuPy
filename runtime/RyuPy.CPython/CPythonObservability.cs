// 按显式环境变量输出临时观测记录；不生成产品源码快照，不计算普通文件摘要。
using System.Diagnostics;
using System.Text.Json;
using RyuPy.Runtime;

namespace RyuPy.CPython;

public sealed partial class CPythonHost
{
    private readonly Dictionary<string, string> loadedModulePaths = new(StringComparer.Ordinal);
    private int liveHandlesAtShutdown;

    // 仅显式启用时落盘；崩溃前最后一个阶段可见，写入失败不改变宿主语义。
    internal static void TraceShutdown(string? path, string stage)
    {
        if (string.IsNullOrEmpty(path)) return;
        try { File.AppendAllText(path, stage + "\n"); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException
            or ArgumentException or NotSupportedException) { }
    }

    // 只在显式报告且给出观察名单时查询当前进程；不加载候选 DLL，不保存无关模块路径。
    private WindowsModuleReport? windowsModuleReport;
    private void StartWindowsModuleReport()
    {
        if (string.IsNullOrEmpty(Environment.GetEnvironmentVariable("RYUPY_CPYTHON_REPORT"))) return;
        string? names = Environment.GetEnvironmentVariable("RYUPY_CPYTHON_WINDOWS_MODULES");
        if (string.IsNullOrWhiteSpace(names)) return;
        windowsModuleReport = new WindowsModuleReport(names);
        windowsModuleReport.Capture("before_provider");
    }

    private sealed class WindowsModuleReport(string names)
    {
        private readonly HashSet<string> watched = new(
            names.Split(';', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries),
            StringComparer.OrdinalIgnoreCase);
        private readonly Dictionary<string, List<string>?> snapshots = new();

        internal void Capture(string phase)
        {
            // 每个阶段重新枚举；保留全部同名映像，不以首个命中掩盖多份 DLL。
            try
            {
                using Process current = Process.GetCurrentProcess();
                List<string> paths = [];
                foreach (ProcessModule module in current.Modules)
                    if (watched.Contains(module.ModuleName)) paths.Add(module.FileName);
                snapshots[phase] = paths;
            }
            catch (Exception error) when (error is System.ComponentModel.Win32Exception
                or InvalidOperationException or NotSupportedException)
            {
                // 不改变应用退出行为；观测不可用与确认未载入必须区分。
                snapshots[phase] = null;
            }
        }

        internal void Write(Utf8JsonWriter writer)
        {
            writer.WriteStartObject("windows_module_paths");
            foreach (var (phase, paths) in snapshots)
            {
                if (paths is null) { writer.WriteNull(phase); continue; }
                writer.WriteStartArray(phase);
                foreach (string path in paths) writer.WriteStringValue(path);
                writer.WriteEndArray();
            }
            writer.WriteEndObject();
        }
    }

    private void CaptureModulePaths()
    {
        if (OperatingSystem.IsWindows()) windowsModuleReport?.Capture("before_shutdown");
        nint paths = Check(Native.rp_loaded_modules());
        nint keys = 0, tuple = 0;
        try
        {
            keys = Check(Native.rp_op(19, paths)); tuple = Check(Native.rp_op(26, keys));
            long count = Native.rp_length(tuple); ThrowIfError();
            for (long i = 0; i < count; i++)
            {
                nint key = Check(Native.rp_op(18, tuple, n: i));
                try { loadedModulePaths[ReadText(key)] = ReadTextOwned(Native.rp_op(6, paths, key)); }
                finally { Native.rp_decref(key); }
            }
        }
        finally { Native.rp_decref(tuple); Native.rp_decref(keys); Native.rp_decref(paths); }
    }
    private void WriteReport()
    {
        string? path = Environment.GetEnvironmentVariable("RYUPY_CPYTHON_REPORT");
        if (string.IsNullOrEmpty(path)) return;
        HostStatistics stats = Statistics;
        using FileStream stream = File.Create(path);
        using var writer = new Utf8JsonWriter(stream, new JsonWriterOptions { Indented = true });
        writer.WriteStartObject();
        writer.WriteString("state", stats.State);
        writer.WriteNumber("bridge_calls", stats.BridgeCalls);
        writer.WriteNumber("active_leases", stats.ActiveLeases);
        writer.WriteNumber("handles", stats.Handles);
        writer.WriteNumber("managed_roots", stats.ManagedRoots);
        writer.WriteNumber("pending_releases", stats.PendingReleases);
        writer.WriteNumber("late_releases", stats.LateReleases);
        writer.WriteNumber("live_handles_at_shutdown", liveHandlesAtShutdown);
        writer.WriteString("container_transfer", synchronizeContainers ? "synchronized" : "proxy");
        writer.WriteString("synchronization_failure", synchronizationFailure);
        writer.WriteString("python_library", pythonPath);
        writer.WriteString("shim_library", shimPath);
        if (OperatingSystem.IsWindows()) windowsModuleReport?.Write(writer);
        WriteStockProgramReport(writer);
        WriteCallCarrierReport(writer);
        WriteExecutionAudit(writer);
        importPolicy?.Write(writer);
#if RYUPY_NATIVE_TEXT_ABI
        WriteTextRole(writer);
#endif
#if RYUPY_TEST_LOCAL_REDUCTIONS
        if (localReductionCounts is { } counts)
        {
            writer.WriteStartArray("experimental_local_reductions");
            foreach (long count in counts) writer.WriteNumberValue(count);
            writer.WriteEndArray();
            writer.WriteBoolean("experimental_reduction_pins_released", sumOriginal == 0 && lenOriginal == 0);
        }
#endif
        WriteInspectReport(writer);
        writer.WriteStartObject("module_paths");
        foreach ((string name, string filename) in loadedModulePaths) writer.WriteString(name, filename);
        writer.WriteEndObject(); writer.WriteEndObject();
    }
    // 关闭后的观测只读纯C计数及托管ledger；没有PythonCall、GIL或CP对象解引用。
    // 只为编译入口权限输出；closed阶段只读冻结托管快照，不重新进入Python。
    private void WriteStockProgramReport(Utf8JsonWriter writer)
    {
        if (!stockProgramAuthorized && !stockProgramExecuting) return;
        writer.WriteStartObject("stock_compiled_program");
        if (stockCallbackFailure is not null) writer.WriteString("callback_failure", stockCallbackFailure);
        KeyValuePair<long, string>[] origins;
        lock (gate) origins = stockExternalOwnerOrigins.ToArray();
        writer.WriteStartArray("external_owned_origins");
        foreach (var origin in origins)
        { writer.WriteStartObject(); writer.WriteNumber("token", origin.Key); writer.WriteString("trace", origin.Value); writer.WriteEndObject(); }
        writer.WriteEndArray();
        writer.WriteBoolean("permission", stockProgramAuthorized);
        writer.WriteBoolean("terminal", stockProgramResult is not null);
        writer.WriteNumber("entry_peak_records", stockProgramEntryRegistry?.PeakCount ?? 0);
        writer.WriteNumber("entry_final_records", stockProgramEntryRegistry?.Count ?? 0);
        writer.WriteNumber("identity_cache_entries", objects.Count);
        lock (gate)
        {
            writer.WriteNumber("internal_proxy_roots", stockProgramProxyRoots.Count);
            writer.WriteNumber("terminal_proxy_owner_records", terminalOwnerRoots.Count);
            writer.WriteNumber("terminal_proxy_peak_records", terminalProxyPeakRecords);
        }
        writer.WriteStartArray("managed_root_types");
        foreach (object root in Roots.Values) writer.WriteStringValue(root.GetType().FullName);
        writer.WriteEndArray();
        if (stockProgramResult is { } result)
        {
            writer.WriteNumber("finalize_result", result.FinalizeResult);
            writer.WriteNumber("native_live", result.NativeLive);
            writer.WriteNumber("destroyed", result.Destroyed);
            writer.WriteNumber("native_calls", result.NativeCalls);
            writer.WriteNumber("core_roots", result.CoreRoots);
            writer.WriteNumber("owned_h", result.OwnedHandles);
            writer.WriteNumber("ledger", result.Ledger);
            writer.WriteNumber("queue", result.Pending);
            writer.WriteNumber("late_releases", result.Late);
            writer.WriteNumber("post_finalize_decrefs", result.PostFinalizeDecrefs);
        }
        writer.WriteEndObject();
    }
}

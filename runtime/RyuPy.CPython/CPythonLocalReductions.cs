#if RYUPY_TEST_LOCAL_REDUCTIONS
// 实验仅覆盖明确的一元小整数列表能力，不能作为其他协议或调用的准入证据。
using RyuPy.Runtime;

namespace RyuPy.CPython;

public sealed partial class CPythonHost
{
    private nint sumOriginal, lenOriginal;
    private long[]? localReductionCounts;

    // 同一 GIL 下由启动租约捕获。故意不注册为可公开的 PythonObject 或 stock 程序所有者。
    // 两条关闭路径均在提交关闭、已无其他外部租约、Finalize 前释放；预检拒绝时仍可重试。
    private void ReleaseLocalReductions()
    {
        nint sum = sumOriginal, len = lenOriginal;
        sumOriginal = lenOriginal = 0;
        if (len != 0) Native.rp_decref(len);
        if (sum != 0) Native.rp_decref(sum);
    }

    private void CaptureLocalReductions()
    {
        if (executionAuditEnabled && !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("RYUPY_CPYTHON_REPORT")))
            localReductionCounts = new long[7];
        if (Environment.GetEnvironmentVariable("RYUPY_TEST_LOCAL_REDUCTIONS") != "1") return;

        nint builtins = Check(Native.rp_cil_interface(1));
        try
        {
            sumOriginal = Check(Native.rp_op(2, builtins, s: "sum"));
            lenOriginal = Check(Native.rp_op(2, builtins, s: "len"));
        }
        catch
        {
            ReleaseLocalReductions();
            throw;
        }
        finally { Native.rp_decref(builtins); }
    }

    private bool ReductionFallback(int reason)
    {
        if (localReductionCounts is not null) localReductionCounts[reason]++;
        return false;
    }

    internal bool TryLocalReduction(PythonObject callable, object?[] args, string[] names,
        object?[] values, out object? result)
    {
        result = null;
        if (sumOriginal == 0 || lenOriginal == 0 || state != 1 ||
            Environment.CurrentManagedThreadId != ownerThread || callable.IsDisposed ||
            !ReferenceEquals(callable.Host, this)) return false;
        bool isSum = callable.Pointer == sumOriginal;
        if (!isSum && callable.Pointer != lenOriginal) return false;

        if (args.Length != 1 || names.Length != 0 || values.Length != 0 || args[0] is not PyList list)
            return ReductionFallback(2);
        if (callbackDepth != 0 || transferDepth != 1 || transferThread != ownerThread ||
            synchronizing || !synchronizeContainers ||
            PyTraceback.CompiledNativeCallSite(out object? globals, out _, out _) != 1 ||
            globals is not PythonObject source || !ReferenceEquals(source.Host, this))
            return ReductionFallback(3);
        if (transfers.TryGetValue(list, out _) || reverse.TryGetValue(list, out _))
            return ReductionFallback(4);

        // PyList 是 sealed；Int32 长度 × 256 不溢出 Int64。拒绝 bool、子类、自定义协议
        // 及不在 CPython 小整数缓存域内的元素/结果，保留旧身份与异常路径。
        long reduced = 0;
        for (int i = 0; i < list.Count; ++i)
        {
            if (list.GetItem(i) is not long value || value is < -5 or > 256)
                return ReductionFallback(5);
            reduced += value;
        }
        long expected = isSum ? reduced : list.Count;
        if (expected is < -5 or > 256) return ReductionFallback(6);

        result = PyOps.CallBuiltin(isSum ? "sum" : "len", args, names, values);
        if (result is not long actual || actual != expected)
            throw new PyRuntimeError("本地整数列表归约不一致");
        if (localReductionCounts is not null) localReductionCounts[isSum ? 0 : 1]++;
        return true;
    }
}
#endif

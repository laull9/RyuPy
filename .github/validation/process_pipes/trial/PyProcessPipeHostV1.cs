// 受信 Linux x64 宿主的单次同步范围；无自动签发、FD 查找或私有 Console 反射。
#if NATIVE_PROCESS_PIPES_V1
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace RyuPy.Runtime;

/// <summary>只适用于在其他代码运行前已取得真实启动端点的独立宿主。不是通用嵌入权限。</summary>
public static class PyProcessPipeHostV1
{
    /// <summary>借用启动端点；宿主保证没有其他写者、描述符替换、启动扩展或进程重入。</summary>
    public static int RunLinuxX64Cp31213(SafeFileHandle stdout, SafeFileHandle stderr,
        TextWriter originalOut, TextWriter originalError, Func<int> entry)
    {
        ArgumentNullException.ThrowIfNull(entry);
        if (!OperatingSystem.IsLinux() || RuntimeInformation.ProcessArchitecture != Architecture.X64
            || !Console.IsOutputRedirected || !Console.IsErrorRedirected
            || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("DOTNET_STARTUP_HOOKS")))
            throw new InvalidOperationException("process pipes V1 requires a clean Linux x64 host");
        // 不是凭 Console 当前值推断原始 writer。两个引用由受信入口提前保留并传入。
        var owner = new PyProcessPipes(originalOut, originalError, stdout, stderr);
        bool borrowOut = false, borrowError = false;
        try
        {
            stdout.DangerousAddRef(ref borrowOut);
            stderr.DangerousAddRef(ref borrowError);
            owner.Begin();
            int code = entry();
            if (!owner.Finished) throw new InvalidOperationException("missing process pipes V1 exit");
            return code;
        }
        finally
        {
            owner.Revoke();
            if (borrowError) stderr.DangerousRelease();
            if (borrowOut) stdout.DangerousRelease();
        }
    }
}

internal sealed class PyProcessPipes
{
    private static PyProcessPipes? lease;
    internal static bool Reserved => Volatile.Read(ref lease) is not null;
    internal static PyProcessPipes? Active => lease is { attached: true, Finished: false } owner ? owner : null;
    private readonly int thread = Environment.CurrentManagedThreadId;
    private readonly TextWriter originalOut, originalError;
    private readonly LinuxPipeEndpoint output, error;
    internal readonly PyStandardStream Output, Error;
    private readonly PipeTextWriter textOut, textError;
    private bool attached;
    internal bool Finished { get; private set; }

    internal PyProcessPipes(TextWriter originalOut, TextWriter originalError, SafeFileHandle stdout, SafeFileHandle stderr)
    {
        this.originalOut = originalOut;
        this.originalError = originalError;
        output = new(this, stdout, 1);
        error = new(this, stderr, 2);
        textOut = new("<stdout>", output, false);
        textError = new("<stderr>", error, true);
        Output = new("<stdout>", null, textOut);
        Error = new("<stderr>", null, textError);
    }

    internal void Begin()
    {
        if (Interlocked.CompareExchange(ref lease, this, null) is not null)
            throw new InvalidOperationException("nested process pipes V1");
        Verify();
        output.Validate(true);
        error.Validate(true);
        if (output.Identity == error.Identity) throw new InvalidOperationException("merged output pipes");
    }

    internal void Verify()
    {
        if (!ReferenceEquals(lease, this) || Finished || thread != Environment.CurrentManagedThreadId
            || !ReferenceEquals(originalOut, Console.Out) || !ReferenceEquals(originalError, Console.Error)
            || PyProvider.Current is not null || PyForeignClassBridge.Current is not null || PyTraceProduct.Enabled)
            throw new InvalidOperationException("process pipes V1 ownership mismatch");
    }

    internal static void Attach()
    {
        if (lease is not { attached: false } owner || PyAtexit.HasCallbacks)
            throw new InvalidOperationException("missing fresh process pipes V1 authority");
        owner.Verify();
        owner.output.Validate(false);
        owner.error.Validate(false);
        owner.attached = true;
    }

    internal void Revoke()
    {
        if (!ReferenceEquals(lease, this)) return;
        textOut.Revoke();
        textError.Revoke();
        Finished = true;
        Interlocked.CompareExchange(ref lease, null, this);
    }
}

public static partial class PySystem
{
    private static void AdmitProcessPipes()
    {
        if (_sys is not null || PyModules.TryCached("sys", out _))
            throw new InvalidOperationException("process pipes V1 requires a fresh sys");
        PyProcessPipes.Attach();
    }

    /// <summary>完整原生冷启动；只有持有进程租约的特定生成入口可用。</summary>
    public static void InitializeProcessPipesV1(string sourceName, string[] args)
    {
        AdmitProcessPipes();
        InitializeState(sourceName, args);
        PyNativeModules.Register();
    }

    /// <summary>无 inspect 的冷启动；不引入完整登记闭包。</summary>
    public static void InitializeCompiledBaseProcessPipesV1(string sourceName, string[] args)
    {
        AdmitProcessPipes();
        InitializeState(sourceName, args);
        PyNativeModules.RegisterBase();
    }
}

public static partial class Builtins
{
    /// <summary>原回调、错误及刷新流程完成后撤销所有已派生的写权限，宿主仍负责底层句柄。</summary>
    public static int FinishProcessPipesV1(int exitCode)
    {
        var owner = PyProcessPipes.Active ?? throw new InvalidOperationException("no active process pipes V1");
        owner.Verify();
        try { return FinishExit(exitCode); }
        finally { owner.Revoke(); }
    }
}
#endif

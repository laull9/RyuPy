// 实验入口只在特性构建内签发。不扩大 stock 模块授权，也不把内建模块交给应用。
#if RYUPY_NATIVE_TEXT_ABI
using RyuPy.Runtime;
using System.Runtime.InteropServices;
using System.Text.Json;
namespace RyuPy.CPython;

internal static class NativeInterfacePolicy
{
    internal static void Validate(JsonElement root)
    {
        if (!OperatingSystem.IsLinux() || RuntimeInformation.ProcessArchitecture != Architecture.X64 ||
            root.EnumerateObject().Count() != 12 ||
            root.EnumerateObject().Select(x => x.Name).Distinct(StringComparer.Ordinal).Count() != 12 ||
            root.GetProperty("schema").GetInt32() != 3 ||
            root.GetProperty("python_version").GetString() != "3.12.13" ||
            root.GetProperty("home").GetString() != "python" ||
            root.GetProperty("library").GetString() != "python/lib/libpython3.12.so.1.0" ||
            root.GetProperty("shim").GetString() != "libryupy_cpython.so" ||
            root.GetProperty("stdlib_provider").GetString() != "csharp_runtime" ||
            root.GetProperty("container_transfer").GetString() != "proxy" ||
            root.GetProperty("modules").GetArrayLength() != 0 ||
            root.GetProperty("native_search_paths").GetArrayLength() != 0 ||
            root.GetProperty("native_inspect_profile").ValueKind != JsonValueKind.False ||
            !root.GetProperty("search_paths").EnumerateArray().Select(s => s.GetString())
                .SequenceEqual(["python/lib/python3.12", "python/lib/python3.12/lib-dynload"]))
            throw new InvalidDataException("native_interface_policy: 只接受固定 ABI 和空模块授权");
        JsonElement policy = root.GetProperty("native_interface_policy");
        if (policy.EnumerateObject().Count() != 4 ||
            policy.GetProperty("schema").GetInt32() != 1 ||
            policy.GetProperty("layout").GetString() != "_io.TextIOWrapper" ||
            policy.GetProperty("lookup").GetString() != "_codecs.lookup" ||
            policy.GetProperty("encoding").GetString() != "utf-8")
            throw new InvalidDataException("native_interface_policy: 接口不符");
    }
}

public static partial class Bootstrap
{
    /// <summary>仅由显式的原生 ABI 产品引用，配置本身不能让其它入口获得权限。</summary>
    public static void StartTextUtf8(string configPath, string[] args)
    {
        if (host is not null || PyProvider.Current is not null || PyForeignClassBridge.Current is not null)
            throw new InvalidOperationException("原生符号入口不允许已有 provider");
        if (PyModules.TryCached("sys", out PyModule? system) && system.GetAttr("argv") is PyList currentArgs)
            args = currentArgs.Items.Select(value => (string)value!).ToArray();
        host = CPythonHost.Start(configPath, args, textInterface: true);
        try { host.PublishTextInterfaces(); }
        catch (Exception startup)
        {
            try { Stop(); }
            catch (Exception cleanup) { throw new AggregateException("原生符号初始化和回滚均失败", startup, cleanup); }
            throw;
        }
    }
}

public sealed partial class CPythonHost
{
    [DllImport(Native.Library)] private static extern int rp_text_freeze();
    [DllImport(Native.Library)] private static extern nint rp_cil_text_layout();
    [DllImport(Native.Library)] private static extern nint rp_text_utf8();
    internal bool HasTextRole { get; private set; }
    private long textUses, coldRejections;
    private IDisposable? textRegistration;
    private bool textBridge;
    internal void PublishTextInterfaces()
    {
        if (!HasTextRole || PyProvider.Current is not null)
            throw new InvalidOperationException("原生符号角色未获授权");
        PyForeignClassBridge.Install(this);
        textBridge = true;
        object root;
        using (Lease lease = Enter())
        {
            if (rp_text_freeze() != 1)
                throw new InvalidOperationException("不能冻结真实 _io.TextIOWrapper 和引导期 UTF-8");
            root = FromOwned(Check(rp_cil_text_layout()))!;
        }
        var lookup = PyNativeFunctions.Create("lookup", ["encoding"], [null], 1, args =>
        {
            if (args[0] is not string encoding || encoding != "utf-8")
            {
                Interlocked.Increment(ref coldRejections);
                throw new PyNotImplementedError("codec outside frozen utf-8 interface");
            }
            // 单次新引用只读取固定缓存的指针与原生结构，普通的描述符和回调仍走原路径。
            using Lease lease = Enter();
            nint ptr = rp_text_utf8();
            if (ptr == 0) throw new PyRuntimeError("引导期 UTF-8 身份已改变");
            Interlocked.Increment(ref textUses);
            return FromOwned(ptr);
        }, ["posonly"]);
        textRegistration = PyModules.PublishTextInterfaces(root, lookup);
    }

    internal void RemoveTextInterfaces()
    {
        try { textRegistration?.Dispose(); }
        finally { if (textBridge) PyForeignClassBridge.Remove(this); }
    }

    private void WriteTextRole(Utf8JsonWriter writer)
    {
        if (!HasTextRole) return;
        writer.WriteStartObject("native_interface_policy");
        writer.WriteNumber("schema", 1);
        writer.WriteBoolean("module_provider", ReferenceEquals(PyProvider.Current, this));
        writer.WriteBoolean("published", textRegistration is not null);
        writer.WriteNumber("utf8_acquisitions", textUses);
        writer.WriteNumber("cold_rejections", coldRejections);
        writer.WriteBoolean("runtime_complete", false);
        writer.WriteEndObject();
    }
}
#endif

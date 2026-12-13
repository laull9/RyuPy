// 编译模块反向导入与CPython单一sys.modules：只为RyuPy拥有的模块安装延迟查找器。
using RyuPy.Runtime;

namespace RyuPy.CPython;

public sealed partial class CPythonHost
{
    /// <inheritdoc />
    public PyModule Import(string name) => PythonCall(() =>
    {
        if (importPolicy is not null) return ModuleFromOwned(importPolicy.Acquire(name), name);
        if (name == "__main__" && entryScript is not null && !entryStarted)
        {
            entryStarted = true;
            string source = File.ReadAllText(entryScript);
            string? trace = Environment.GetEnvironmentVariable("RYUPY_CPYTHON_SHUTDOWN_TRACE");
            TraceShutdown(trace, "entry-native-entered");
            int result = Native.rp_run_entry(entryScript, source);
            TraceShutdown(trace, "entry-native-returned");
            if (result != 0) ThrowError();
            PyModule main = ModuleFromOwned(Check(Native.rp_op(1, s: name)), name);
            TraceShutdown(trace, "entry-module-returned");
            return main;
        }
        return ModuleFromOwned(Check(Native.rp_op(1, s: name)), name);
    }, directDelegatedEntry: name == "__main__" && entryScript is not null
        && Environment.CurrentManagedThreadId == ownerThread && OperatingSystem.IsWindows()
        && !System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported);

    /// <summary>所有CPython模块指针共用唯一视图；sys.modules是初始化与替换的权威。</summary>
    private PyModule ModuleFromOwned(nint pointer, string? name = null)
    {
        if (objects.TryGetValue(pointer, out WeakReference<object>? weak)
            && weak.TryGetTarget(out object? existing) && existing is PyModule cached
            && reverse.TryGetValue(cached, out ManagedReference? reference)
            && reference.Owner is { IsDisposed: false })
        {
            Native.rp_decref(pointer);
            if (name is not null) imported[name] = cached;
            return cached;
        }
        // 显式释放后的旧视图仍可能由用户持有；新导入必须建立可用的唯一视图。
        if (objects.TryGetValue(pointer, out weak) && weak.TryGetTarget(out object? stale))
            foreach (string key in imported.Where(pair => ReferenceEquals(pair.Value, stale)).Select(pair => pair.Key).ToArray())
                imported.Remove(key);
        string moduleName;
        try { moduleName = name ?? ReadTextOwned(Native.rp_op(2, pointer, s: "__name__")); }
        catch { Native.rp_decref(pointer); throw; }
        var foreign = new PythonObject(this, pointer);
        PyModule module = PyProvider.Module(moduleName, foreign.GetAttr, (_, key, value) => foreign.SetAttr(key, value), foreign);
        imported[moduleName] = module;
        objects[pointer] = new(module);
        reverse.Add(module, new ManagedReference(0, pointer, foreign));
        return module;
    }
    /// <inheritdoc />
    public void Registered(string name)
    {
        using Lease lease = Enter();
        if (importPolicy?.Register(name) ?? !Owns(name)) compiled.Add(name);
    }
    private readonly HashSet<string> compiled = new(StringComparer.Ordinal);
    /// <inheritdoc />
    public void Initializing(PyModule module)
    {
        using Lease lease = Enter(); nint pointer = ToPython(module);
        try { Native.rp_decref(Check(Native.rp_op(23, pointer, s: module.Name))); }
        finally { Native.rp_decref(pointer); }
    }
    /// <inheritdoc />
    public void Failed(string name) { using Lease lease = Enter(); Native.rp_decref(Check(Native.rp_op(30, s: name))); }
    private void InstallImports()
    {
        using Lease lease = Enter();
        // 旧导出 ABI 保留；产品仅安装默认方法 factory，候选空源码不进入求值器。
        Native.rp_decref(Check(Native.rp_install_imports(nativeMethodsEnabled ? "" : LegacyMethodWrapper)));
        Native.rp_decref(Check(Native.rp_install_native_imports()));
        // 仅legacy包装器在用户代码之前捕获；普通程序无需初始化类桥的其它描述符。
        // owned引用沿现有类桥关闭路径释放，业务类定义与sys.modules替换不会再触发导入。
        if (!nativeMethodsEnabled)
        {
            nint module = Check(Native.rp_op(1, s: "_ryupy_imports"));
            try { _wrapMethodFn = Check(Native.rp_op(2, module, s: "_rp_wrap_method")); }
            finally { Native.rp_decref(module); }
        }
    }

}

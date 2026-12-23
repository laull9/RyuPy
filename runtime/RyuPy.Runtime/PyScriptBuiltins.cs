#if NATIVE_SCRIPT_BUILTINS
// 真实文件脚本的预置builtins模块；旧登记/普通字典运算不增加读写分派。
namespace RyuPy.Runtime;

public static partial class PyModules
{
    private static Registration? canonicalBuiltinCode;
    [System.ThreadStatic] private static bool? scriptScope;
    private static int activeScriptReaders;
    internal static bool NativeScriptBuiltinsActive => System.Threading.Volatile.Read(ref activeScriptReaders) != 0;

    private static void RunScopedFileMain()
    {
        bool? enclosing = scriptScope;
        scriptScope = false;
        try { Import("__main__"); }
        finally
        {
            if (scriptScope == true) System.Threading.Interlocked.Decrement(ref activeScriptReaders);
            scriptScope = enclosing;
        }
    }

    // 只在显式Runtime内编译；已注册的原生共享字典在脚本运行期间不能偷偷改变静态调用目标。
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.AggressiveInlining)]
    internal static void RequireWritableBuiltinMap(PyDict map)
    {
        if (NativeScriptBuiltinsActive && ReferenceEquals(map, PyModuleBuiltins.Default))
            throw new PyNotImplementedError("mutation of canonical builtins dictionary requires dynamic builtin dispatch");
    }
    private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<PyModule, object> scriptBuiltinOwners = new();
    private static readonly object scriptBuiltinMarker = new();

    // 只有内建注册器能留下此对象身份，重注册同名原生/用户模块不能冒领。
    internal static void RegisterNativeBuiltin(PyModuleGet getter, PyModuleSet setter)
    {
        RegisterNativeLazy("builtins", "", "", static () => { }, getter, setter);
        canonicalBuiltinCode = Registry["builtins"];
    }

    internal static bool ProtectsScriptBuiltins(PyModule module) => NativeScriptBuiltinsActive && scriptBuiltinOwners.TryGetValue(module, out _);

    /// <summary>只允许有来源的文件入口初始化一次；用真正的原生注册对象预置同一缓存。</summary>
    public static object NativeFileBuiltins(string owner)
    {
        if (scriptScope != false || owner != "__main__" || PyProvider.Current is not null
            || !Cache.TryGetValue(owner, out var main) || main.State != 1
            || !Registry.TryGetValue(owner, out var entry) || entry.InstanceCode is not null
            || !entry.MetadataEnabled || !entry.FileBackedByGlobal || !main.MatchesNativeGetter(entry.Get, false)
            || !ResourceLocations.TryGetValue(main, out var source) || source.IsPackage || source.Kind is not (1 or 2)
            || canonicalBuiltinCode is not { } code
            || !Registry.TryGetValue("builtins", out var current) || !ReferenceEquals(code, current))
            throw new PyNotImplementedError("file entry requires original native builtins and a located script");
        if (!PyModuleBuiltins.HasOriginalBindings()) throw new PyNotImplementedError("canonical builtins bindings changed before native file entry");
        if (!Cache.TryGetValue("builtins", out var builtin))
            builtin = InitializeRegisteredModule("builtins", null, null, code);
        if (!builtin.MatchesNativeGetter(code.Get, true))
            throw new PyNotImplementedError("file entry builtins cache was replaced");
        scriptBuiltinOwners.GetValue(main, static _ => scriptBuiltinMarker);
        System.Threading.Interlocked.Increment(ref activeScriptReaders);
        scriptScope = true;
        return builtin;
    }
}

#endif

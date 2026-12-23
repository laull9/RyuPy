// 普通硬源绝对具名导入：首先完整准备 fromlist；随后每读一个值，调用者才写一个目标。
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    private sealed class HardNamedStamp {}
    private sealed class HardPrepared(string fallback, PyModule? owner, object?[] names)
    {
        internal readonly string Fallback = fallback;
        internal readonly PyModule? Owner = owner;
        private int index;
        internal void Expect(string key)
        {
            if (index >= names.Length || names[index] is not string expected || expected != key)
                throw new PyRuntimeError("out of order prepared source read");
            index++;
        }
    }
    private static ConditionalWeakTable<Registration, HardNamedStamp>? HardNamedSources;
    /// <summary>仅编译器在真实注册完成、执行首个模块体之前绑定。后续同名重登记不继承。</summary>
    public static void SealHardNamedSource(string name, PyModuleInit init)
    {
        if (PyProvider.Current is not null || Cache.ContainsKey(name)
            || !Registry.TryGetValue(name, out var r) || r.Init != init
            || r.NativeRegistration || r.InstanceCode is not null || !r.MetadataEnabled
            || !r.FileBackedByGlobal || r.ResourceLocation is not { Kind: 1 or 2 }) return;
        (HardNamedSources ??= new()).GetValue(r, static _ => new());
    }
    private static bool Stamped(Registration r) => HardNamedSources is not null
        && HardNamedSources.TryGetValue(r, out _) && (r.ResourceLocation is { Kind: 1 }
        || r.ResourceLocation is { Kind: 2 } && DefaultSourceAuthority.Contains(r));
    private static bool SameSource(PyModule p, Registration r) => p.ForeignObject is null
        && ResourceLocations.TryGetValue(p, out var loc) && ReferenceEquals(loc, r.ResourceLocation);
    private static PyNotImplementedError HardNamedUnknown(string reason) =>
        new("compiled named fromlist: " + reason);
    /// <summary>非认证站点在运行 Python 代码前回到旧的逐项路径。已开始准备后不重放。</summary>
    public static object PrepareHardNamedFromList(string name, object?[] names, object?[] absent)
    {
        if (PyProvider.Current is not null || !Registry.TryGetValue(name, out var r) || !Stamped(r)
            || r.ResourceLocation is not { IsPackage: true } || r.Package != name
            || Cache.TryGetValue(name, out var old) && !SameSource(old, r)) return new HardPrepared(name, null, names);
        var missing = new HashSet<string>(StringComparer.Ordinal);
        foreach (var key in absent)
        {
            if (key is not string k || !missing.Add(k)) throw new PyRuntimeError("invalid frozen missing keys");
        }
        var targets = new Dictionary<string, Registration>(StringComparer.Ordinal);
        foreach (var value in names)
        {
            if (value is not string k || k.Length == 0 || k.Contains('.') || k == "*")
                throw new PyRuntimeError("invalid frozen named member");
            string child = name + "." + k;
            if (missing.Contains(k))
            {
                if (Registry.ContainsKey(child) || CandidateRoots.Contains(child)
                    || ActiveUnavailable.ContainsKey(child) || OutsideSources.Contains(child)) return new HardPrepared(name, null, names);
            }
            else
            {
                if (!Registry.TryGetValue(child, out var target) || !Stamped(target)
                    || target.ResourceLocation?.Kind != r.ResourceLocation.Kind
                    || Cache.TryGetValue(child, out var cached) && !SameSource(cached, target)) return new HardPrepared(name, null, names);
                targets[k] = target;
            }
        }
        var module = Import(name);
        if (!SameSource(module, r)) throw HardNamedUnknown("owner changed during initialization");
        try { _ = module.GetAttr("__path__"); }
        catch (PyAttributeError) { return new HardPrepared(name, module, names); }
        foreach (var value in names)
        {
            string k = (string)value!;
            try { _ = module.GetAttr(k); continue; }
            catch (PyAttributeError) { }
            if (module.GetAttr("__name__") is not string current || current != name)
                throw HardNamedUnknown("public package name changed");
            string child = name + "." + k;
            if (Cache.ContainsKey(child)) continue; // 缓存命中不探路、不重新挂接父属性。
            if (!Registry.TryGetValue(name, out var actual) || !ReferenceEquals(actual, r)
                || !Cache.TryGetValue(name, out var owner) || !ReferenceEquals(owner, module))
                throw HardNamedUnknown("package cache or registration changed during preparation");
            if (!targets.TryGetValue(k, out var target))
            {
                if (Registry.ContainsKey(child) || !missing.Contains(k))
                    throw HardNamedUnknown("member registration changed");
                RejectFinderHooks();
                var path = module.GetAttr("__path__");
                if (path is PyList { Count: 0 } || path is PyTuple t && t.GetType() == typeof(PyTuple) && t.Length == 0) continue;
                RequireOriginalSearchPath(module, path);
                if (r.ResourceLocation.Kind == 1 && !AbsentAtLiveSource(r.ResourceLocation.Anchor, k))
                    throw HardNamedUnknown("live source directory no longer proves absence");
                continue;
            }
            if (!Registry.TryGetValue(child, out var actualChild) || !ReferenceEquals(actualChild, target))
                throw HardNamedUnknown("child registration changed");
            try { _ = Import(child); }
            catch (PyModuleNotFoundError error)
            {
                object? prior = PyErrors.EnterHandler(error);
                try
                {
                    object? failed;
                    try { failed = PyObject.ReadImportErrorName(error, requireComparableName: true); }
                    catch (PyBaseException lookup) { PyErrors.PrepareRaise(lookup); throw; }
                    if (failed is null or PyNone) throw;
                    if (failed is not string exact) throw HardNamedUnknown("custom ModuleNotFoundError.name");
                    if (exact != child) throw;
                }
                finally { PyErrors.LeaveHandler(prior); }
            }
        }
        return new HardPrepared(name, module, names);
    }

    private static bool AbsentAtLiveSource(string anchor, string key)
    {
        var dir = Path.GetDirectoryName(anchor);
        if (dir is null) return false;
        try
        {
            foreach (var entry in Directory.EnumerateFileSystemEntries(dir))
            {
                string file = Path.GetFileName(entry); int dot = file.IndexOf('.');
                if (!string.Equals(dot < 0 ? file : file[..dot], key, StringComparison.OrdinalIgnoreCase)) continue;
                string ext = dot < 0 ? "" : file[dot..];
                if (ext == "" || ext.Equals(".py", StringComparison.OrdinalIgnoreCase) || ext.Equals(".pyc", StringComparison.OrdinalIgnoreCase)
                    || ext.EndsWith(".so", StringComparison.OrdinalIgnoreCase) || ext.EndsWith(".pyd", StringComparison.OrdinalIgnoreCase)) return false;
            }
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }
    /// <summary>未签发保持原操作；已准备使用原对象，不重新导入、再次初始化或补写父属性。</summary>
    public static object? ReadHardNamedFromList(object prepared, string member)
    {
        if (prepared is not HardPrepared receipt) throw new PyRuntimeError("invalid prepared hard package");
        receipt.Expect(member);
        if (receipt.Owner is not PyModule owner) return ImportAttr(receipt.Fallback, member);
        try { return owner.GetAttr(member); }
        catch (PyAttributeError) { }
        if (owner.GetAttr("__name__") is not string name) throw HardNamedUnknown("non-string public package name");
        if (Cache.TryGetValue(name + "." + member, out var cached)) return cached;
        throw ImportAttributeMissing(owner, name, member);
    }
}

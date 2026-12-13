// 单条已认证的包 → 直系源码文件星号边。不能从公开元数据、旧实例或外部协议推断权限。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    /// <summary>包的真实初始化上下文及编译器解析的绝对来源；拒绝覆盖、循环及自定义导出。</summary>
    public static void ImportInstanceStar(object context, string owner, string source)
    {
        var execution = Context(context);
        if (PyProvider.Current is not null || !ReferenceEquals(execution.Builtins, PyModuleBuiltins.Default)
            || !source.StartsWith(owner + ".", StringComparison.Ordinal)
            || source.Length <= owner.Length + 1 || source.IndexOf('.', owner.Length + 1) >= 0)
            throw RefuseStar("invalid execution domain");
        var dstCode = PyModules.StarCode(owner, owner, package: true);
        var srcCode = PyModules.StarCode(source, owner, package: false);
        var dst = StarGlobals(dstCode, execution.State);
        ImportGuard(context);
        if (RelativePackage(execution.State) != owner) throw RefuseStar("changed package");
        PyModules.TryCached(source, out var before);
        var loaded = PyModules.Import(source);
        // 导入本身会运行用户代码，必须重新核对两端注册、缓存对象、父挂接与唯一实例字典。
        if (PyProvider.Current is not null || !ReferenceEquals(dst, StarGlobals(dstCode, execution.State))
            || !PyModules.TryCached(source, out var current) || !ReferenceEquals(current, loaded))
            throw RefuseStar("changed module cache");
        // 失败目标以新实例重试时，已完成子模块的缓存命中不会重新写父挂接。
        bool attached = dst.TryGet(source[(owner.Length + 1)..], out object? child);
        if (attached ? !ReferenceEquals(loaded, child) : !ReferenceEquals(before, loaded))
            throw RefuseStar("changed parent binding");
        var src = StarGlobals(srcCode, null);
        if (ReferenceEquals(dst, src) || src.TryGet("__all__", out _))
            throw RefuseStar("expected distinct implicit namespaces");
        // 先验证全部冲突，绝不依赖托管析构时序。仅快照名，执行阶段每个值均现取现写。
        var names = new List<string>();
        foreach (object? item in src.Keys)
        {
            if (item is not string key) throw RefuseStar("non-string key");
            if (key.StartsWith('_')) continue;
            if (dst.TryGet(key, out _)) throw RefuseStar("existing destination key");
            names.Add(key);
        }
        foreach (string key in names)
        {
            if (dst.TryGet(key, out _)) throw RefuseStar("destination changed");
            dst.Set(key, loaded.GetAttr(key));
        }
    }

    private static PyDict StarGlobals(PyCompiledModuleCode expected, PyModuleInstanceState? active)
    {
        if (!ReferenceEquals(expected, PyModules.StarCode(expected.Name, expected.Package, expected.IsPackage))
            || !PyModules.TryCached(expected.Name, out var m) || m.State != (active is null ? 2 : 1)
            || m.ForeignObject is not null || !States.TryGetValue(m, out var state)
            || (active is not null && !ReferenceEquals(state, active)) || !ReferenceEquals(state.Code, expected)
            || state.NativeGlobals is not { } dict || m.Metadata?.Spec is not { } spec)
            throw RefuseStar("wrong registered instance or initialization phase");
        // 在任何字典查找前排除可触发相等性钩子的键。注册和状态引用才是身份依据。
        foreach (object? key in dict.Keys)
            if (key is not string) throw RefuseStar("non-string key");
        if (dict.TryGet("__getattr__", out _) || !dict.TryGet("__spec__", out var actual)
            || !ReferenceEquals(actual, spec) || !PyModuleSpec.IsOriginal(spec)
            || !dict.TryGet("__name__", out var name) || name is not string full || full != expected.Name
            || !dict.TryGet("__package__", out var p) || p is not string parent || parent != expected.Package
            || dict.TryGet("__path__", out var path) != expected.IsPackage
            || (expected.IsPackage && !m.Metadata.SearchPathUnchanged(path)))
            throw RefuseStar("non-ordinary module");
        return dict;
    }

    private static PyNotImplementedError RefuseStar(string reason) => new("instance star: " + reason);
}

public static partial class PyModules
{
    internal static PyCompiledModuleCode StarCode(string name, string parent, bool package)
    {
        if (!Registry.TryGetValue(name, out var registration)
            || registration.InstanceCode is not { StockEntry: false, StockModule: false } code
            || code.Name != name || code.Package != parent || code.IsPackage != package)
            throw new PyNotImplementedError("instance star: ordinary registered source required");
        return code;
    }
}

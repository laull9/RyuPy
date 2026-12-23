// 已冻结原生包的命名导入：保留 IMPORT_NAME 返回对象；整个 fromlist 完成前不写任何调用者绑定。
namespace RyuPy.Runtime;

public static partial class PyModules
{
    /// <summary>一次导入、从左到右完整处理命名 fromlist；包含重复名称，不保存 getter 的返回值。</summary>
    public static object PrepareNativeFromList(string name, object?[] fromlist)
    {
        PyModule module = Import(name);
        if (!PyModuleInstances.TryNativePackageGlobals(module, out _))
            throw new PyNotImplementedError("named fromlist: source package replaced by an unsupported module");
        PrepareNativeMembers(module, fromlist);
        return module;
    }

    private static void PrepareNativeMembers(PyModule module, object?[] fromlist)
    {
        try { _ = module.GetAttr("__path__"); }
        catch (PyAttributeError) { return; }
        foreach (object? item in fromlist)
        {
            if (item is not string member || member == "*") throw new PyRuntimeError("invalid named fromlist member");
            try { _ = module.GetAttr(member); continue; }
            catch (PyAttributeError) { }
            if (module.GetAttr("__name__") is not string publicName)
                throw new PyNotImplementedError("named fromlist: non-string module name");
            string child = publicName + "." + member;
            if (Cache.ContainsKey(child)) continue;
            // 编译期 FROM 名表已参与闭图：任何存在的直接源码子模块都有登记。新 finder /
            // 改名/改搜索路径不能作为缺失证据；缓存命中不触碰搜寻或再次挂接父属性。
            if (!Registry.ContainsKey(child) && !CandidateRoots.Contains(child) && !ActiveUnavailable.ContainsKey(child))
            {
                RejectFinderHooks();
                RequireOriginalSearchPath(module, module.GetAttr("__path__"));
                if (publicName != module.Name || OutsideSources.Contains(child))
                    throw new PyNotImplementedError("named fromlist: unproven child source");
                continue;
            }
            try { _ = Import(child); }
            catch (PyModuleNotFoundError missing)
            {
                object? prior = PyErrors.EnterHandler(missing);
                try
                {
                    object? failed = PyObject.ReadImportErrorName(missing, requireComparableName: true);
                    if (failed is null or PyNone) throw;
                    if (failed is not string actual) throw new PyNotImplementedError("named fromlist: custom missing name comparison");
                    if (actual != child) throw;
                }
                finally { PyErrors.LeaveHandler(prior); }
            }
        }
    }

    /// <summary>IMPORT_FROM 的每次读取仅用第一阶段返回的原对象；中途失败时已经写入的扩展名不回滚。</summary>
    public static object? ReadNativeFromList(object imported, string name)
    {
        if (imported is not PyModule module || !PyModuleInstances.TryNativePackageGlobals(module, out var globals))
            throw new PyRuntimeError("invalid prepared native package");
        try { return module.GetAttr(name); }
        catch (PyAttributeError) { }
        string? publicName = null;
        try { publicName = module.GetAttr("__name__") as string; }
        catch (PyBaseException) { }
        if (publicName is not null && Cache.TryGetValue(publicName + "." + name, out PyModule? child)) return child;
        // CP 从模块实际字典读取 __file__，不触发模块的 __getattr__，也不回退到构建来源。
        string? path = globals.TryGet("__file__", out var file) ? file as string : null;
        bool initializing = false;
        if (path is not null)
        {
            // spec 及其 _initializing 的读取/真值查询仍可能有副作用；这些读失败不覆盖原 ImportError。
            try { initializing = PyOps.Truthy(PyObject.GetAttr(module.GetAttr("__spec__"), "_initializing")); }
            catch (PyBaseException) { }
        }
        string source = PyRepr.Repr(publicName ?? "<unknown module name>");
        string detail = initializing
            ? $"partially initialized module {source} (most likely due to a circular import)"
            : source;
        var error = new PyImportError($"cannot import name {PyRepr.Repr(name)} from {detail} ({path ?? "unknown location"})");
        error.UserAttributes["name"] = (object?)publicName ?? PyNone.Instance;
        error.UserAttributes["path"] = (object?)path ?? PyNone.Instance;
        throw ImportPathError(error);
    }
}

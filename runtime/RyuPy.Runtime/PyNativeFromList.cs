// 已冻结原生包的命名导入：保留 IMPORT_NAME 返回对象；整个 fromlist 完成前不写任何调用者绑定。
namespace RyuPy.Runtime;

public static partial class PyModules
{
    /// <summary>一次导入、从左到右完整处理命名 fromlist；包含重复名称，不保存 getter 的返回值。</summary>
    public static object PrepareNativeFromList(string name, object?[] fromlist)
        => PrepareFrozenFromList(name, fromlist, []);

    /// <summary>负向证据仅限编译器实际扫描的这个源包目录和本次字面名字；无证据则显式拒绝。</summary>
    public static object PrepareFrozenFromList(string name, object?[] fromlist, object?[] absent)
    {
        if (!Registry.TryGetValue(name, out var registration) || registration.InstanceCode is not { } code)
            throw new PyNotImplementedError("named fromlist: no compiled source package registration");
        PyModule module = Import(name);
        if (!PyModuleInstances.OwnsNativePackageCode(module, code))
            throw new PyNotImplementedError("named fromlist: source package replaced by an unsupported module");
        PrepareNativeMembers(module, name, fromlist, absent,null);
        return module;
    }

    private static void PrepareNativeMembers(PyModule module, string expected, object?[] fromlist, object?[] absent,System.Action<string>? plannedLoad)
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
                if (publicName != expected || module.Name != expected || OutsideSources.Contains(child)
                    || System.Array.IndexOf(absent, member) < 0)
                    throw new PyNotImplementedError("named fromlist: unproven child source");
                continue;
            }
            try { if(plannedLoad is null)_=Import(child);else plannedLoad(child); }
            catch (PyModuleNotFoundError missing)
            {
                object? prior = PyErrors.EnterHandler(missing);
                try
                {
                    object? failed;
                    try { failed = PyObject.ReadImportErrorName(missing, requireComparableName: true); }
                    catch (PyBaseException ex) { PyErrors.PrepareRaise(ex); throw; }
                    if (failed is null or PyNone) throw;
                    if (failed is not string actual) throw new PyNotImplementedError("named fromlist: custom missing name comparison");
                    if (actual != child) throw;
                }
                finally { PyErrors.LeaveHandler(prior); }
            }
        }
    }

#if RYUPY_NATIVE_ORIGIN
    // 本次活跃实例已经完成同名缓存/路径/注册认证。普通 fromlist 无闭图加载凭据，继续走其原 Import。
    internal static object PrepareOwnedFrozenFromList(PyModule module,PyCompiledModuleCode expected,object?[] fromlist,System.Action<string> plannedLoad, bool completed=false)
    {
        if(PyProvider.Current is not null || module.State!=(completed?2:1) || !Cache.TryGetValue(expected.Name,out var current) || !ReferenceEquals(module,current)
            || !Registry.TryGetValue(expected.Name,out var registration) || !ReferenceEquals(expected,registration.InstanceCode)
            || !PyModuleInstances.OwnsNativePackageCode(module,expected))throw new PyNotImplementedError("self fromlist: changed active owner");
        PrepareNativeMembers(module,expected.Name,fromlist,[],plannedLoad);
        return module;
    }
#endif
    /// <summary>IMPORT_FROM 的每次读取仅用第一阶段返回的原对象；中途失败时已经写入的扩展名不回滚。</summary>
    public static object? ReadNativeFromList(object imported, string name)
    {
        if (imported is not PyModule module || !PyModuleInstances.TryNativePackageGlobals(module, out var globals))
            throw new PyRuntimeError("invalid prepared native package");
        return ReadActualFromList(module,globals,name);
    }
    // 已核验真实来源字典的非包命名站点也复用相同 ImportError.name/path、缓存和异常创建语义。
    internal static object? ReadActualFromList(PyModule module,PyDict globals,string name)
    {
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

public static partial class PyModuleInstances
{
    // 普通调用方只拿到标明路径的收据，不复算可变 __package__，不复读 __import__。
    private sealed record RelativeReceipt(object Value, bool Frozen);
    /// <summary>仅编译器闭图已证站点可发送逐名字的负向证据；重绑包时保持旧相对导入合同。</summary>
    public static object FrozenRelativeFromList(object context, string name, long level,
        object?[] fromlist, string expected, object?[] absent)
    {
        ImportGuard(context);
        if (PyProvider.Current is not null)
            throw new PyNotImplementedError("frozen relative fromlist requires native source");
        string actual = ResolveRelative(context, name, level);
        return actual == expected
            ? new RelativeReceipt(PyModules.PrepareFrozenFromList(actual, fromlist, absent), true)
            : new RelativeReceipt(PyModules.RelativeFromList(actual, fromlist), false);
    }

    /// <summary>从同一站点保留的一次导入结果读取，不重试或切换命名空间。</summary>
    public static object? ReadFrozenRelative(object context, object prepared, string name)
    {
        _ = Context(context);
        if (prepared is not RelativeReceipt site) throw new PyRuntimeError("invalid frozen relative receipt");
        return site.Frozen ? PyModules.ReadNativeFromList(site.Value, name) :
            RelativeImportAttr(context, site.Value, name);
    }
}

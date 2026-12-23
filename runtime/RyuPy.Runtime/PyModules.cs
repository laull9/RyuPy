// 模块对象与普通导入机制；受限缓存别名的校验和来源记录隔离在 CacheAliases 冷路。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>模块初始化委托：执行模块顶层代码。</summary>
public delegate void PyModuleInit();

/// <summary>读取模块变量的委托；名字未声明时抛 <see cref="PyAttributeError"/>。</summary>
public delegate object? PyModuleGet(string name);

/// <summary>写入模块变量的委托；名字未声明时交给运行时动态字典。</summary>
public delegate void PyModuleSet(PyModule module, string name, object? value);

/// <summary>
/// Python 模块对象（M2.7）。
/// </summary>
/// <remarks>
/// legacy模块变量通过编译期getter/setter访问静态槽，未声明属性保留动态字典。
/// 显式实例模块复用委托接口，全部公开属性只进入自身唯一PyDict；不复制静态槽。
/// </remarks>
public sealed class PyModule
{
    /// <summary>点分绝对模块名；入口模块是 <c>__main__</c>。</summary>
    public string Name { get; }

    /// <summary>外部provider模块的真实对象协议；普通原生模块为空。</summary>
    public IPyForeignObject? ForeignObject { get; internal set; }

    /// <summary><c>__package__</c>。</summary>
    public string Package { get; }

    /// <summary><c>__file__</c>。</summary>
    public string File { get; }

    /// <summary>0 = 未初始化，1 = 初始化中，2 = 已完成。</summary>
    internal int State;
    // 由内部注册签发，不从可改公开属性推断父包来源。
    internal bool IsNativeRegistration { get; }

    private readonly PyModuleInit init;
    private readonly PyModuleGet get;
    private readonly PyModuleSet set;
    private readonly bool fileBackedByGlobal;
    private readonly bool legacyResourceMetadata;
    // 真正字典存储独立于来源元数据；公开新模块不伪造Metadata来启用槽语义。
    private readonly bool instanceGlobals;

#if RYUPY_NATIVE_ORIGIN
    internal bool RegistryPackageMetadata;
#endif
    internal PyModuleMetadata? Metadata { get; set; }

    /// <summary>未声明属性的动态字典（子模块、运行时挂载的属性）。</summary>
    internal Dictionary<string, object?> DynamicAttributes { get; } = new(StringComparer.Ordinal);

    internal PyModule(
        string name,
        string package,
        string file,
        PyModuleInit init,
        PyModuleGet get,
        PyModuleSet set,
        bool fileBackedByGlobal = false,
        bool legacyResourceMetadata = false,
        bool instanceGlobals = false,
        bool isNativeRegistration = false
    )
    {
        IsNativeRegistration = isNativeRegistration;
        this.instanceGlobals = instanceGlobals;
        this.fileBackedByGlobal = fileBackedByGlobal;
        this.legacyResourceMetadata = legacyResourceMetadata;
        Name = name;
        Package = package;
        File = file;
        this.init = init;
        this.get = get;
        this.set = set;
    }

#if NATIVE_FROZEN_FORWARD
    internal bool OwnsLegacyGlobals(CompiledCodeSource unit) =>
        !instanceGlobals && ForeignObject is null && get == unit.LegacyGetter && Name == unit.InitialName;
#endif

    internal void RunInit() => init();

    // PyProvider.Module 也允许无 ForeignObject 的自定义访问器；不能用缺失外来指针冒领描述符。
    internal bool NativeClassDescriptor => ForeignObject is null && (!instanceGlobals || PyModuleInstances.IsInstance(this));

    /// <summary>读取模块属性：动态字典 → 特殊名字 → 编译期槽位。</summary>
    public object? GetAttr(string name)
    {
        // 数据描述符先于字典及缺失钩子；外来来源保留真实对象协议。
#if NATIVE_MODULE_SUBCLASS
        if (name == "__class__" && NativeClassDescriptor) return PyModuleConstructor.ActualType(this);
#else
        if (name == "__class__" && NativeClassDescriptor) return PyModuleIdentity.Root;
#endif
        if (instanceGlobals && Metadata is null && ForeignObject is null
            && PyModuleConstructor.TryAttribute(this, name, out var attr)) return attr;
        if (instanceGlobals) return get(name);
        if (DynamicAttributes.TryGetValue(name, out var dynamicValue))
        {
            return dynamicValue;
        }
        if (PyModuleMetadata.IsName(name))
        {
            // 旧十参资源ABI没有元数据槽；保持缺属性和getter副作用，不冒领新能力。
            if (legacyResourceMetadata) return get(name);
            // 真实编译槽即使未绑定也不回退初始快照，外部读写与模块内部保持同一状态。
            if (fileBackedByGlobal && Metadata is not null) return get(name);
            try { return get(name); }
            catch (PyAttributeError) when (Metadata is not null) { return Metadata.Attribute(name); }
            catch (PyAttributeError) when (name is "__spec__" or "__loader__")
            { throw new PyNotImplementedError("module spec/loader metadata requires an explicitly registered source module"); }
        }
        switch (name)
        {
            case "__name__":
                return fileBackedByGlobal && Metadata is not null ? get(name) : Name;
            case "__package__":
                return fileBackedByGlobal && Metadata is not null ? get(name) : Package;
            case "__file__":
#if RYUPY_NATIVE_ORIGIN
                if(RegistryPackageMetadata)return get(name);
#endif
                // 编译器明确声明的槽是可写 Python 值；未绑定错误不能被初始路径吞掉。
                return fileBackedByGlobal ? get(name) : File;
        }
        return get(name);
    }

    /// <summary>写模块属性：编译期槽位优先，未声明的名字进动态字典。</summary>
    public void SetAttr(string name, object? value)
    {
        if (name == "__class__" && NativeClassDescriptor)
        {
#if NATIVE_MODULE_SUBCLASS
            if (PyModuleConstructor.ActualType(this) is PyClass subtype)
            {
                if (ReferenceEquals(subtype, value)) return;
                throw new PyNotImplementedError("module subclass layout reassignment");
            }
#endif
            PyModuleIdentity.Assign(value);
            return;
        }
        set(this, name, value);
        Publications?.Record(name);
    }

    // 仅由认证的纯导入包开启，失败重试创建新模块，不共享先前尝试的键顺序。
    internal PyModules.FacadeLog? Publications { get; set; }

    /// <inheritdoc />
    public override string ToString() => PyModuleConstructor.Display(this) ?? $"<module '{Name}'>";
}

/// <summary>
/// 模块注册表与导入机制（M2.7）。
/// </summary>
/// <remarks>
/// 语义要点：
/// <list type="bullet">
/// <item>导入前先登记模块对象（初始化中），循环导入能看到部分初始化的状态；</item>
/// <item>重复导入返回同一个对象，模块代码只执行一次；</item>
/// <item>初始化抛异常时移除缓存条目，之后重试会重新执行模块代码；</item>
/// <item>未注册的模块名抛 <c>ModuleNotFoundError</c>（消息与 CPython 一致）。</item>
/// </list>
/// 注册表由生成的 <c>__init_functions</c> 在入口处填充，因此只有编译时可达的模块能被导入。
/// </remarks>
public static partial class PyModules
{
    private sealed class Registration(
        string package,
        string file,
        PyModuleInit init,
        PyModuleGet get,
        PyModuleSet set,
        string? resolvedFile = null,
        bool fileBackedByGlobal = false,
        ResourceLocation? resourceLocation = null,
        bool metadataEnabled = false,
        PyCompiledModuleCode? instanceCode = null,
        bool nativeRegistration = false
    )
    {
        public bool NativeRegistration { get; } = nativeRegistration;
#if RYUPY_NATIVE_TEXT_ABI
        internal Dictionary<string, object?>? NativeStore { get; set; }
#endif
        public ResourceLocation? ResourceLocation { get; } = resourceLocation;
        public bool MetadataEnabled { get; } = metadataEnabled;
        public PyCompiledModuleCode? InstanceCode { get; } = instanceCode;
        public string Package { get; } = package;
        // File 仅用于原诊断来源映射，不改 warnings 的既有 basename 合同。
        public string File { get; } = file;
        public string ResolvedFile { get; } = resolvedFile ?? file;
        public bool FileBackedByGlobal { get; } = fileBackedByGlobal;
        public PyModuleInit Init { get; } = init;
        public PyModuleGet Get { get; } = get;
        public PyModuleSet Set { get; } = set;
    }

    private static readonly Dictionary<string, Registration> Registry = new(StringComparer.Ordinal);
    private static readonly Dictionary<string, PyModule> Cache = new(StringComparer.Ordinal);

    /// <summary>类定义冷路读取已注册模块的真实全局槽，不导入、不借缓存模块的固定 Name。</summary>
    internal static bool TryGetClassDefinitionModule(string key, out object? value)
    {
        value = null;
        if (!Registry.TryGetValue(key, out var registration)) return false;
        // 任意值均保原引用；真实 getter 错误不能被当作未知来源吞掉。
        value = registration.Get("__name__");
        return true;
    }

    /// <summary>从帧文件标识查唯一模块；当前编译器可能只存 basename，歧义不能猜测。</summary>
    public static string? ModuleForFile(string file)
    {
        string? found = null;
        foreach (var pair in Registry)
        {
            if (pair.Value.File.Length == 0 || !string.Equals(pair.Value.File, file, StringComparison.Ordinal)) continue;
            if (found is not null)
                throw new PyNotImplementedError("warning source file maps to multiple modules");
            found = pair.Key;
        }
        return found;
    }

    /// <summary>登记一个已编译模块。同名重复登记以最后一次为准。</summary>
    public static void Register(
        string name,
        string package,
        string file,
        PyModuleInit init,
        PyModuleGet get,
        PyModuleSet set
    )
    {
        EnsureRegistrationAvoidsCacheAliases(name);
        Registry[name] = new Registration(package, file, init, get, set);
        PyProvider.Current?.Registered(name);
    }

    /// <summary>登记原生模块属性；对象缓存与普通编译模块共享，属性写入保持实时可见。</summary>
    public static void RegisterNative(string name, Dictionary<string, object?> attributes, Action<string, object?>? beforeSet = null)
    {
        RegisterNativeDictionary(name, attributes, static () => { }, beforeSet, false);
    }

    // 平台自己的固定字典注册与公开 RegisterNative 明确区分；不把任意主机回调当成模块来源。
    internal static void RegisterBootstrapDictionary(string name, Dictionary<string, object?> attributes,
        Action<string, object?>? beforeSet = null, PyModuleInit? initialize = null)
        => RegisterNativeDictionary(name, attributes, initialize ?? (static () => { }), beforeSet, true);

    private static void RegisterNativeDictionary(string name, Dictionary<string, object?> attributes,
        PyModuleInit initialize, Action<string, object?>? beforeSet, bool bootstrap, string? declaredPackage = null)
    {
        var registration = NewNativeRegistration(name, declaredPackage ?? (name.Contains('.') ? name[..name.LastIndexOf('.')] : ""), "", initialize,
            key => attributes.TryGetValue(key, out object? value) ? value
                : throw new PyAttributeError($"module '{name}' has no attribute '{key}'"),
            (_, key, value) => { beforeSet?.Invoke(key, value); attributes[key] = value; });
#if RYUPY_NATIVE_ORIGIN
        if (bootstrap && PyProvider.Current is null) NoteOriginalDictionary(name, registration, attributes);
#endif
#if RYUPY_NATIVE_TEXT_ABI
        if (name is "io" or "codecs") registration.NativeStore = attributes;
#endif
    }

    // 与普通Register共用生命周期；仅内部native模块可签发来源，不扩公开ABI。
    internal static void RegisterNativeLazy(string name, string package, string file,
        PyModuleInit init, PyModuleGet get, PyModuleSet set)
        => NewNativeRegistration(name, package, file, init, get, set);

    private static Registration NewNativeRegistration(string name, string package, string file,
        PyModuleInit init, PyModuleGet get, PyModuleSet set)
    {
        EnsureRegistrationAvoidsCacheAliases(name);
        var registration = new Registration(package, file, init, get, set, nativeRegistration: true);
        Registry[name] = registration;
        PyProvider.Current?.Registered(name);
        return registration;
    }

    internal static Dictionary<string, PyModule> CacheSnapshot() => new(Cache, StringComparer.Ordinal);
    /// <summary>读取已有Runtime模块缓存；供入口组合获取初始化前的argv来源。</summary>
    public static bool TryCached(string name, [System.Diagnostics.CodeAnalysis.NotNullWhen(true)] out PyModule? module) => Cache.TryGetValue(name, out module);

    /// <summary>导入模块；已缓存或正在初始化时直接返回现有对象。</summary>
    /// <remarks>
    /// 与 CPython 一致，点分模块先初始化父包（例如 <c>a.b.c</c> 依次初始化 <c>a</c>、
    /// <c>a.b</c>）。父包初始化期间可能已经反向导入了本模块，因此父包返回后要
    /// **重新检查缓存**，避免重复执行模块代码。
    /// </remarks>
    public static PyModule Import(string name)
    {
        #if RYUPY_NATIVE_ORIGIN
        PyModuleInstances.CheckUnplannedOriginImport();
#endif
        PyModuleInstances.CheckUnplannedDagImport();
        return ImportCore(name,null);
    }
    // 单个已认证站点给出缓存中的原父包；实际注册、来源路径、初始化和失败清理仍只有一条实现。
    internal static PyModule ImportDagSource(string name,string root,PyCompiledModuleCode rootCode)
    {
        if(PyProvider.Current is not null || !Cache.TryGetValue(root,out var parent) || !PyModuleInstances.OwnsNativePackageCode(parent,rootCode))
            throw new PyNotImplementedError("instance star: wrong DAG import root");
        return ImportCore(name,parent);
    }
    private static PyModule ImportCore(string name,PyModule? authenticatedParent)
    {
        if (PyProvider.Current is { } provider && provider.Owns(name)) return provider.Import(name);
        if (Cache.TryGetValue(name, out var cached))
        {
            return cached;
        }

        ActivateCandidates(name, finder: false);
        PyModule? parent = null;
        string? childName = null;
        int dot = name.LastIndexOf('.');
        if (dot > 0)
        {
            parent = authenticatedParent ?? Import(name[..dot]);
            childName = name[(dot + 1)..];
            // 父包初始化时可能已经通过 `from . import child` 导入了本模块。
            if (Cache.TryGetValue(name, out var early))
            {
                return early;
            }
        }

        if (!Registry.TryGetValue(name, out var registration))
        {
            RejectCacheAliasDescendant(name);
            _ = ThrowUnavailableImport(name, parent, childName);
            // 只在缺模块异常诞生处记录现场；不得在模块初始化 catch 中重挂外来异常。
            throw PyErrors.FromClr(new PyModuleNotFoundError($"No module named '{name}'"));
        }

#if RYUPY_NATIVE_ORIGIN
        if(RegistryChildren.TryGetValue(registration,out var childOrigin))RequireIndexedChild(childOrigin,parent);
        else if(parent is not null && CompletedDictionaries.TryGetValue(parent,out var publisher)
            && RegistryPackages.TryGetValue(publisher,out _))throw CatalogReject("child is not in declared native package search index");
#endif
        RequireSourceImportPath(name, parent, childName, registration);
        return InitializeRegisteredModule(name, parent, childName, registration);
    }

    // 普通导入与发现所需的父导入共用唯一生命周期；调用方各自完成查找和末次缓存短路。
    // 不再递归查父或重读path/hooks，避免find_spec已检查过的getter被再次消费。
    private static PyModule InitializeRegisteredModule(string name, PyModule? parent,
        string? childName, Registration registration)
    {
        var module = registration.InstanceCode is { } code ? PyModuleInstances.Create(code) : new PyModule(
            name,
            registration.Package,
            registration.ResolvedFile,
            registration.Init,
            registration.Get,
            registration.Set,
            registration.FileBackedByGlobal,
            registration.ResourceLocation is not null && !registration.MetadataEnabled,
            isNativeRegistration: registration.NativeRegistration
        );
        if (registration.InstanceCode is null && registration.MetadataEnabled && registration.ResourceLocation is { } source)
            module.Metadata = source.Kind == 0
                ? PyModuleMetadata.WithoutLocation(name, source.IsPackage)
                : new PyModuleMetadata(name, registration.ResolvedFile, source.IsPackage);
#if RYUPY_NATIVE_ORIGIN
        if(RegistryPackages.TryGetValue(registration,out var catalog))PrepareRegistryPackage(catalog,module);
#endif
        // 必须先登记再执行：循环导入的另一端需要看到「初始化中」的模块对象。
        if (registration.ResourceLocation is { } resourceLocation && !ResourceLocations.TryGetValue(module, out _))
            ResourceLocations.Add(module, resourceLocation);
        BindDefaultSource(module, registration);
        // 只为真实原生包的本次导入写公开 spec。即使正文重绑 __spec__，finally 也还原原对象。
        var initializingSpec = registration.InstanceCode is { IsPackage: true, StockModule: false, StockEntry: false }
            ? module.Metadata?.Spec : null;
        if (initializingSpec is not null) PyModuleSpec.Put(initializingSpec, "_initializing", true);
        Cache[name] = module;
        module.State = 1;
#if RYUPY_NATIVE_ORIGIN
        using var structural=PyModuleInstances.BeginLineage(registration.InstanceCode,module);
#endif
        try
        {
            PyProvider.Current?.Initializing(module);
            module.RunInit();
#if RYUPY_NATIVE_ORIGIN
            if(registration.InstanceCode is {IsPackage:true} codeDone)PyModuleInstances.NoteLineageComplete(codeDone,module);
#endif
            module.State = 2;
#if RYUPY_NATIVE_ORIGIN
            if (registration.NativeRegistration && OriginalDictionaries.TryGetValue(registration, out _))
                CompletedDictionaries.Add(module, registration);
#endif
        }
        catch
        {
            // 失败模块不能留在缓存里；已经成功导入的依赖保留。
            if (Cache.TryGetValue(name, out var current) && ReferenceEquals(current, module)) Cache.Remove(name);
            PyProvider.Current?.Failed(name);
            throw;
        }
        finally
        {
            if (initializingSpec is not null) PyModuleSpec.Put(initializingSpec, "_initializing", false);
        }

        // 成功导入后挂到父包上，`pkg.sub` 才能像 CPython 一样直接取到子模块。
        if (parent is not null && childName is not null)
        {
            parent.SetAttr(childName, module);
        }
        return module;
    }

    /// <summary><c>from m import name</c>：先取属性，缺属性时尝试导入子模块。</summary>
    public static object? ImportAttr(string moduleName, string name)
    {
        var module = Import(moduleName);
        try
        {
            return module.GetAttr(name);
        }
        catch (PyAttributeError missing)
        {
            if (CacheAliasNames?.Contains(moduleName) == true)
            {
                // 已有属性仍走原对象；未知子模块域先拒绝，保留 getter 缺属性与外层异常链。
                PyErrors.Prepare(missing);
                throw CacheAliasUnsupported("missing attributes cannot fall back to alias submodules", missing);
            }
        }
        var submodule = moduleName + "." + name;
        if (PyProvider.Current?.Owns(submodule) == true || Registry.ContainsKey(submodule) || CandidateRoots.Contains(submodule) || ActiveUnavailable.ContainsKey(submodule))
        {
            PyModule? imported = null;
            try { imported = Import(submodule); }
            catch (PyModuleNotFoundError missing)
            {
                object? previous = PyErrors.EnterHandler(missing);
                try
                {
                    object? failedName;
                    try { failedName = PyObject.ReadImportErrorName(missing, requireComparableName: true); }
                    catch (PyBaseException lookup) { PyErrors.PrepareRaise(lookup); throw; }
                    if (failedName is null or PyNone) throw;
                    if (failedName is not string failed)
                        throw new PyNotImplementedError("import: custom ModuleNotFoundError.name comparison is not implemented") { Context = missing };
                    if (!string.Equals(failed, submodule, StringComparison.Ordinal)) throw;
                }
                finally { PyErrors.LeaveHandler(previous); }
            }
            // 仅导入调用参与同名抑制，既有外层发布的setter错误仍原样传播。
            if (imported is not null)
            {
                // 同域源码循环：缓存先登记，父属性只由外层成功初始化发布。
                // 仅检查实际对象与绑定，不读取可重绑的公开名称或重跑 getter。
                if (imported.State == 1 && PyProvider.Current is null
                    && name.Length != 0 && !name.Contains('.')
                    && module.Name == moduleName && imported.Name == submodule
                    && module.Metadata is not null && imported.Metadata is not null
                    && Cache.TryGetValue(moduleName, out var owner) && ReferenceEquals(owner, module)
                    && Cache.TryGetValue(submodule, out var child) && ReferenceEquals(child, imported)
                    && ResourceLocations.TryGetValue(module, out var parentSource)
                    && parentSource is { IsPackage: true, Kind: 0 or 1 or 2 }
                    && ResourceLocations.TryGetValue(imported, out var childSource)
                    && childSource.Kind == parentSource.Kind)
                    return imported;
                module.SetAttr(name, imported);
                return imported;
            }
            // 正文可能发布父属性后再抛同名MNFE；不能盲转错误或重新执行失败子模块。
            // 离开missing的handler再读取，以免最终ImportError残留被抑制异常的context。
            try { return module.GetAttr(name); }
            catch (PyAttributeError) { }
            if (Cache.TryGetValue(submodule, out PyModule? partial)) return partial;
        }
        throw ImportAttributeMissing(module, moduleName, name);
    }

    /// <summary>执行入口模块（<c>__main__</c>）；开启 <c>RYUPY_STATS</c> 时从这里开始计执行耗时。</summary>
    public static void RunMain()
    {
        PyStats.MarkMainStart();
        Import("__main__");
    }

    /// <summary>编译期字符串比较助手（生成的模块 getter / setter 用）。</summary>
    public static bool SameName(string left, string right) =>
        string.Equals(left, right, StringComparison.Ordinal);

    /// <summary>模块没有该属性时抛 <c>AttributeError</c>。</summary>
    public static void MissingAttr(string module, string name) =>
        throw new PyAttributeError($"module '{module}' has no attribute '{name}'");

    /// <summary>legacy未声明属性写动态字典；实例模块仍写唯一globals。</summary>
    public static void SetDynamic(PyModule module, string name, object? value)
    {
        if (name == "__class__" && module.NativeClassDescriptor)
        {
            PyModuleIdentity.Assign(value);
            return;
        }
        // 新ParseError的静态catch身份不能被公开legacy动态写入口绕过。
        if (module.IsNativeRegistration && module.Name == PyXmlElementTree.ModuleName && name == "ParseError")
            module.SetAttr(name, value);
        else if (PyModuleInstances.IsInstance(module)) module.SetAttr(name, value);
        else module.DynamicAttributes[name] = value;
    }
}

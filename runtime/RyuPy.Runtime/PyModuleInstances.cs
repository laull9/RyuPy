// 编译模块实例冷路：代码描述不持实例，唯一真实globals由模块委托及执行context共同持有。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

/// <summary>编译器实例入口ABI；参数是每次执行独立捕获builtins的内部context。</summary>
public delegate void PyModuleExecute(object state);

// 不可变代码身份；注册替换不会改动已创建实例的代码及来源。
internal sealed record PyCompiledModuleCode(string Name, string Package, string File,
    bool IsPackage, PyModuleExecute Execute, bool StockEntry = false, bool StockModule = false);

internal sealed class PyModuleInstanceState
{
    internal readonly PyCompiledModuleCode? Code;
    internal readonly PyDict? NativeGlobals;
    internal readonly IPyModuleNamespace? ForeignGlobals;
    internal readonly IPyForeignObject? ForeignModule;
    internal WeakReference<PyModule>? Peer;
    // 仅外来Exec事务使用：0未开始，1执行中，2成功，3失败终态。
    internal int BoundStatus;
    internal PyModuleInstanceState(PyCompiledModuleCode? code, IPyModuleNamespace? foreign = null,
        IPyForeignObject? module = null)
    { Code = code; ForeignGlobals = foreign; ForeignModule = module; if (foreign is null) NativeGlobals = new(); }
    // 来源载体持后端以便活读；Python可见属性只返回View，不泄漏适配器身份。
    internal object Globals => (object?)NativeGlobals ?? ForeignGlobals!;
    internal object View => PyModuleNamespaceAccess.View(Globals);
    internal bool TryGet(string name, out object? value) => NativeGlobals is { } native
        ? native.TryGet(name, out value) : ForeignGlobals!.TryGet(name, out value);
    internal object? GetOrDefault(string name, object? fallback) => TryGet(name, out var value) ? value : fallback;
    internal void Set(string name, object? value)
    { if (NativeGlobals is { } native) native.Set(name, value); else ForeignGlobals!.Set(name, value); }
    internal bool DeleteIfPresent(string name) => NativeGlobals is { } native
        ? native.DeleteIfPresent(name) : ForeignGlobals!.DeleteIfPresent(name);
    internal bool IsNativePackage => NativeGlobals is not null &&
        Code is { IsPackage: true, StockEntry: false, StockModule: false };
    internal object? GetAttr(string name)
    {
        if (name == "__dict__") return View;
        if (TryGet(name, out var value)) return value;
        // PEP 562：只有对象属性读取回退；函数体全局读取仍直接查字典及其 builtins。
        if (IsNativePackage && TryGet("__getattr__", out var hook))
            return PyOps.CallValue(hook, [name], [], []);
        throw MissingAttr(name);
    }
    internal PyAttributeError MissingAttr(string name) => new(
        TryGet("__name__", out var current) && current is string moduleName
            ? $"module '{moduleName}' has no attribute '{name}'" : $"module has no attribute '{name}'");
    internal void SetAttr(string name, object? value)
    {
        if (name == "__dict__") throw new PyAttributeError("readonly attribute");
        Set(name, value);
    }
}

// 每次执行捕获同一builtins后端；其键替换活读，模块键重绑只影响新定义。
internal sealed record PyModuleExecutionContext(PyModuleInstanceState State, object Builtins)
{
    internal bool TryBuiltin(string name, out object? value) => PyModuleNamespaceAccess.TryGet(Builtins, name, out value);
    internal object BuiltinsView => PyModuleNamespaceAccess.View(Builtins);
}

/// <summary>CLR宿主与编译器实例ABI；公开loader冷路复用真实字典执行机制。</summary>
public static partial class PyModuleInstances
{
    private static readonly ConditionalWeakTable<PyModule, PyModuleInstanceState> States = new();

    // 只有原登记的同一不可变代码才能消费该目录的编译期缺失证明；sys.modules 替换不能冒领。
    internal static bool OwnsNativePackageCode(PyModule module, PyCompiledModuleCode code) =>
        States.TryGetValue(module, out var state) && state.IsNativePackage && ReferenceEquals(state.Code, code);

    internal static bool TryNativePackageGlobals(PyModule module, out PyDict globals)
    {
        if (States.TryGetValue(module, out var state) && state.IsNativePackage)
        {
            globals = state.NativeGlobals!;
            return true;
        }
        globals = null!;
        return false;
    }

    /// <summary>从当前注册的不可变代码描述创建未缓存、未执行的独立实例。</summary>
    public static PyModule Create(string registeredName) => PyModules.CreateRegisteredInstance(registeredName);

    internal static PyModule Create(PyCompiledModuleCode code)
    {
        // 入口资格由driver冻结；provider只分配存储，不重放源码或迁移旧静态槽。
        if (code.StockEntry && PyProvider.Current is not IPyCompiledModuleNamespaceProvider)
            throw new PyNotImplementedError("compiled stock entry requires a real module namespace provider");
        if (code.StockModule && PyProvider.Current is not IPyCompiledSourceNamespaceProvider)
            throw new PyNotImplementedError("compiled stock module requires a real module namespace provider");
        PyCompiledModuleNamespace? foreign = code.StockModule
            ? ((IPyCompiledSourceNamespaceProvider)PyProvider.Current!).CreateModuleNamespace(code.Name)
            : code.StockEntry
                ? ((IPyCompiledModuleNamespaceProvider)PyProvider.Current!).CreateEntryNamespace(code.Name)
                : null;
        var state = new PyModuleInstanceState(code, foreign?.Globals, foreign?.Module);
        var metadata = new PyModuleMetadata(code.Name, code.File, code.IsPackage, code);
        if (foreign is null && code.Name != "__main__")
        {
            // 原生源码导入：先建模块基础键，再填规格/位置；正文前补入 builtins。
            // 不重排既有字典，也不改变入口及外来命名空间的写入顺序。
            state.Set("__name__", code.Name);
            state.Set("__doc__", PyNone.Instance);
            state.Set("__package__", code.Package);
            state.Set("__loader__", metadata.Initial("__loader__"));
            state.Set("__spec__", metadata.Initial("__spec__"));
            if (code.IsPackage) state.Set("__path__", metadata.Initial("__path__"));
            state.Set("__file__", code.File);
            state.Set("__cached__", metadata.Initial("__cached__"));
            state.Set("__builtins__", PyModuleBuiltins.Default);
        }
        else
        {
            state.Set("__name__", code.Name); state.Set("__package__", code.Package);
            state.Set("__file__", code.File); state.Set("__doc__", PyNone.Instance);
            // 外来 profile 在 Execute 捕获环境之前提供 canonical builtins，避免顶层与新 F 分属两份字典。
            object builtins = PyModuleBuiltins.Default;
            if (foreign is not null && PyProvider.Current is IPyCompiledBuiltinsProvider builtinProvider
                && builtinProvider.TryGetCompiledBuiltins(out var supplied))
                builtins = supplied?.ViewObject ?? throw new PyRuntimeError("compiled builtins has no dictionary identity");
            state.Set("__builtins__", builtins);
            foreach (string name in new[] { "__spec__", "__loader__", "__cached__", "__path__" })
            {
                object? value = metadata.Initial(name);
                if (value is not PyUnbound) state.Set(name, value);
            }
        }
        // 复用原getter/setter，legacy属性热路不增加CWT查询或实例state字段。
        var module = new PyModule(code.Name, code.Package, code.File, () => Execute(code, state, registered: true),
            state.GetAttr, (_, name, value) => state.SetAttr(name, value), fileBackedByGlobal: true, instanceGlobals: true)
            { Metadata = metadata, ForeignObject = foreign?.Module };
        States.Add(module, state);
        if (foreign is not null)
        {
            if (code.StockModule)
                ((IPyCompiledSourceNamespaceProvider)PyProvider.Current!).PublishModuleNamespace(module, foreign);
            else
                ((IPyCompiledModuleNamespaceProvider)PyProvider.Current!).PublishEntryNamespace(module, foreign);
        }
        PyModules.BindDefaultInstance(module, code);
        return module;
    }

    // 默认模块创建只分配真实存储与五个基本键，不提前插入builtins或绑定来源代码。
#if NATIVE_MODULE_SUBCLASS
    internal static PyModule CreateRawModule()
    {
        var state = new PyModuleInstanceState(null);
        var module = new PyModule("", "", "", () => Execute(state), state.GetAttr,
            (_, key, value) => state.SetAttr(key, value), instanceGlobals: true);
        States.Add(module, state);
        return module;
    }

#endif
    internal static PyModule CreateEmpty(string name)
    {
        var state = new PyModuleInstanceState(null);
        state.Set("__name__", name);
        foreach (string key in new[] { "__doc__", "__package__", "__loader__", "__spec__" })
            state.Set(key, PyNone.Instance);
        var module = new PyModule(name, "", "", () => Execute(state), state.GetAttr,
            (_, key, value) => state.SetAttr(key, value), instanceGlobals: true);
        States.Add(module, state);
        return module;
    }

    // 执行来源只由loader提供，目标只提供globals；不能误执行目标自己的默认import代码。
    internal static void Execute(PyCompiledModuleCode code, PyModule target)
    {
        if (!States.TryGetValue(target, out var state))
            throw new PyNotImplementedError("module has no instance globals capability");
        Execute(code, state);
    }

    /// <summary>每次原地执行，不清未覆盖键、不操作导入缓存、不回滚已写入状态。</summary>
    public static void Execute(PyModule module)
    {
        if (!States.TryGetValue(module, out var state))
            throw new PyNotImplementedError("module has no instance execution capability");
        Execute(state);
    }
    private static void Execute(PyModuleInstanceState state) => Execute(state.Code
        ?? throw new PyNotImplementedError("module has no default import code"), state);

    private static void Execute(PyCompiledModuleCode code, PyModuleInstanceState state, bool registered = false)
    {
        // 与exec一致：缺键时在正文前真实补入共享默认环境；已有非法值不能被fallback吞掉。
        if (!state.TryGet("__builtins__", out object? value))
        {
            // 外来初始模块由Host在Exec前安装canonical真实dict；不能注入另一执行域的托管字典。
            if (state.ForeignGlobals is not null)
                throw new PyNotImplementedError("foreign module requires host-provided __builtins__ before execution");
            value = PyModuleBuiltins.Default;
            state.Set("__builtins__", value);
        }
        object builtins = PyModuleNamespaceAccess.RequireBuiltins(value);
        var context = new PyModuleExecutionContext(state, builtins);
        if (state.ForeignGlobals is not null)
            PyCompiledExecutionRequest.Execute(state.View, context.BuiltinsView, code.File, () => code.Execute(context));
        #if RYUPY_NATIVE_ORIGIN
        else if (RunQualifiedOrigin(code, context, registered)) { }
#endif
        else if (orderedPlans is not null && orderedPlans.TryGetValue(code, out var plan))
        {
            if (!registered) throw RefuseStar("ordered initialization requires registered import");
            ExecuteOrdered(code, context, plan);
        }
        else if (publishedEdges is not null && publishedEdges.TryGetValue(code, out var reader))
            ExecuteReader(context, reader, registered);
        else if (StarDags is null || !StartDag(code,context,registered)) code.Execute(context);
    }
    private static PyModuleExecutionContext Context(object state) => state as PyModuleExecutionContext
        ?? throw new PyRuntimeError("invalid compiled module execution context");

    /// <summary>Python模块名查找：唯一globals，随后本次执行捕获的真实builtins。</summary>
    public static object? LoadName(object state, string name)
    {
        var context = Context(state);
        if (context.State.TryGet(name, out var value) || context.TryBuiltin(name, out value)) return value;
        if (ReferenceEquals(context.Builtins, PyModuleBuiltins.Default) && PyModuleBuiltins.IsUnsupported(name))
            throw new PyNotImplementedError($"builtin '{name}' is not implemented");
        throw new PyNameError($"name '{name}' is not defined");
    }
    /// <summary>所有公开名字写入唯一globals，不经过第二份镜像。</summary>
    public static void StoreName(object state, string name, object? value)
    {
        var context=Context(state);
        context.State.Set(name,value);
#if RYUPY_NATIVE_ORIGIN
        // 普通源码写入不是导入/复制签收，即便对象相同，也不能沿用前一个定义的凭据。
        if(ActiveOrigin is {Node.ValueFlow:true} origin && ReferenceEquals(origin.Context,context))
            origin.Writes.Remove(name);
#endif
        if(StarDags is not null && CurrentDag is {Watched:not null} active && ReferenceEquals(active.Context,context))
            NoteMixed(active,name,value,null,null,null);
    }
    /// <summary>来源保存实例state，绝不按模块名字回注册表寻找另一实例。</summary>
    public static object ExecutionSource(object state) => PyTraceback.CreateModuleExecutionSource(Context(state).State);
    internal static bool IsInstance(PyModule module) => States.TryGetValue(module, out _);
    internal static void DeleteAttr(PyModule module, string name)
    {
        if (!States.TryGetValue(module, out var state))
            throw new PyNotImplementedError("module attribute deletion requires global-slot synchronization");
        if (name == "__dict__") throw new PyAttributeError("readonly attribute");
        if (!state.DeleteIfPresent(name))
            throw state.MissingAttr(name);
    }
}

public static partial class PyModules
{
    /// <summary>注册真实实例源码能力；来源1/2及受校验provider bundle来源3有效。</summary>
    public static void RegisterInstanceSourceLocated(string name, string package, string diagnosticFile,
        long locationKind, string locationValue, bool isPackage, PyModuleExecute execute)
        => RegisterInstanceCode(name, package, diagnosticFile, locationKind, locationValue, isPackage, execute, false);

    /// <summary>编译器冻结的stock入口ABI；与旧显式Instance注册分开，禁止按运行期名称猜资格。</summary>
    public static void RegisterStockEntrySourceLocated(string name, string package, string diagnosticFile,
        long locationKind, string locationValue, bool isPackage, PyModuleExecute execute)
        => RegisterInstanceCode(name, package, diagnosticFile, locationKind, locationValue, isPackage, execute, true);

    /// <summary>编译器冻结的完整源码模块ABI；真实globals能力与旧入口首切分别声明。</summary>
    public static void RegisterStockModuleSourceLocated(string name, string package, string diagnosticFile,
        long locationKind, string locationValue, bool isPackage, PyModuleExecute execute)
        => RegisterInstanceCode(name, package, diagnosticFile, locationKind, locationValue, isPackage, execute,
            stockEntry: false, stockModule: true);

    private static void RegisterInstanceCode(string name, string package, string diagnosticFile,
        long locationKind, string locationValue, bool isPackage, PyModuleExecute execute, bool stockEntry,
        bool stockModule = false)
    {
        EnsureRegistrationAvoidsCacheAliases(name);
        if (locationKind is not (1 or 2 or 3)) throw new PyNotImplementedError("instance modules require an explicit source location");
        string resolved = PyModuleLocations.Resolve(locationKind, locationValue);
        var code = new PyCompiledModuleCode(name, package, resolved, isPackage, execute, stockEntry, stockModule);
        Registry[name] = new Registration(package, diagnosticFile, () => { },
            _ => throw new PyRuntimeError("instance code has no singleton globals"), SetDynamic,
            resolved, true, new ResourceLocation(isPackage, locationKind, resolved), true, code);
        PyProvider.Current?.Registered(name);
    }
    internal static PyModule CreateRegisteredInstance(string name)
    {
        if (!Registry.TryGetValue(name, out var registration)) throw new PyModuleNotFoundError($"No module named '{name}'");
        if (registration.InstanceCode is not { } code) throw new PyNotImplementedError("registered module has no instance execution capability");
        var module = PyModuleInstances.Create(code);
        if (registration.ResourceLocation is { } source && !ResourceLocations.TryGetValue(module, out _)) ResourceLocations.Add(module, source);
        return module;
    }
}

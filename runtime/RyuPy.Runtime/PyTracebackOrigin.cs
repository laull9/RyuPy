// 帧只保存真实函数来源引用；模块根使用每次执行新建的内部标记，不按文件名猜测身份。
using System;

namespace RyuPy.Runtime;

internal sealed class ModuleExecutionSource
{
    internal readonly object Module;
    internal readonly CompiledCodeSource? Source;
    internal readonly object? Globals;
    // 只有具context的新来源捕获；旧构造器保持未知，不能从可变globals反推快照。
    internal readonly object? Builtins;
    // 指向本次真实执行；同一实例也可能由 loader 原地执行多次，不能仅比较 globals。
    internal readonly PyModuleExecutionContext? InstanceContext;
    internal readonly object EntryModule;
    // 只在本次实际执行的模块内复用首层序列子类，不依赖 __module__ 或其他可写元数据。
    internal System.Collections.Generic.HashSet<PyClass>? NativeSequenceBases;
    // 仅当编译器为普通菱形选用独立冷入口时才分配；与 ABC 权限互不相通。
    internal System.Collections.Generic.Dictionary<string, PyClass>? NativeSiblingBases;
    internal System.Collections.Generic.Dictionary<string, PyClass>? NativeDataclassTemplates;
    // 仅限本次已提交的视图族，兄弟菱形和序列权限均不互通。
    internal System.Collections.Generic.Dictionary<string, PyClass>? NativeViewBases;
    // 本地普通声明槽：不能与专用 ABC、动态类或跨模块类的权限混用。
    internal System.Collections.Generic.Dictionary<string, PyClass>? NativeSlotBases;
    // 旧ABI的原值语义保持，不将字符串重新解释为代码或注册名。
    internal ModuleExecutionSource(object? module) => Module = EntryModule = module ?? PyNone.Instance;
    internal ModuleExecutionSource(object module, CompiledCodeSource source, object? globals, object entry)
    { Module = module; Source = source; Globals = globals; EntryModule = entry; }
    internal ModuleExecutionSource(object module, CompiledCodeSource source, object globals, object entry,
        PyModuleExecutionContext context) : this(module, source, globals, entry)
    { Builtins = context.Builtins; InstanceContext = context; }
}

public static partial class PyTraceback
{
    // 平行数组不产生逐调用帧对象；PopTo/Reset负责清除已失效的强引用。
    private static object?[] _origins = new object?[InitialFrameCapacity];

    /// <summary>编译器在每次实际模块执行入口创建来源，不跨失败重试复用。</summary>
    public static object CreateModuleExecutionSource(object? module) => new ModuleExecutionSource(module);

    /// <summary>保存已由编译器证明的真实来源；热入口不转换值、不调用用户协议。</summary>
    public static long PushFrameWithOrigin(string file, string function, object? origin) =>
        PushFrameCore(file, function, origin);

    // 仅供编译普通类的冷路径核对同次外层模块执行。只看有效深度内的对象身份，
    // 不按可写模块名搜索，不把曾经弹出的帧、函数或签名冒充模块初始化者。
    internal static bool ContainsActiveModuleExecution(ModuleExecutionSource owner)
    {
        for (int i = _depth - 1; i >= 0; --i)
            if (ReferenceEquals(_origins[i], owner)) return true;
        return false;
    }

    /// <summary>类定义冷路只认最内模块来源；实例直接读自身字典，legacy保注册槽语义。</summary>
    internal static bool TryGetClassDefinitionModule(out object? value)
    {
        value = null;
        // 函数的可写 __module__ 不是类体 globals；未知/静态帧也不能借用外层模块。
        if (_depth == 0 || _origins[_depth - 1] is not ModuleExecutionSource source) return false;
        if (source.Module is PyModuleInstanceState state)
            return state.TryGet("__name__", out value);
        return source.Module is string key && PyModules.TryGetClassDefinitionModule(key, out value);
    }

    /// <summary>只读最内帧的当前真实模块成员；不是公开Python frame API，不执行真值fallback。</summary>
    public static object GetCallerModule()
    {
        object? origin = _depth == 0 ? null : _origins[_depth - 1];
        return origin switch
        {
            PyFunction function => function.Module,
            ModuleExecutionSource { Module: PyModuleInstanceState state } => state.GetOrDefault("__name__", PyNone.Instance) ?? PyNone.Instance,
            ModuleExecutionSource module => module.Module,
            // 未知静态/native帧不能向下搜索并冒用外层身份；非法内部来源同样明确失败。
            _ => throw (PyNotImplementedError)PyErrors.PrepareRaise(new PyNotImplementedError(
                "current frame has no supported function origin")),
        };
    }
}

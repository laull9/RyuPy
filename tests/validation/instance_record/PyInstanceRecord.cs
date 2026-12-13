// 仅供已签发的包初始化器。Python 可改名字是值，不是 owner 或代码身份。
using System;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    internal static ModuleExecutionSource RequireRecordOwner(PyModuleInstanceState state)
    {
        if (PyProvider.Current is not null
            || state.Code is not { StockEntry: false, StockModule: false, IsPackage: true } code
            || code.Name != code.Package || state.NativeGlobals is not { } dictionary
            || !PyModules.IsActiveRecordOwner(code)
            || !PyModules.TryCached(code.Name, out var module) || module.State != 1
            || !States.TryGetValue(module, out var current) || !ReferenceEquals(current, state)
            || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource origin
            || origin.Source is not { IsInstance: true } unit || unit.InitialName != code.Name
            || !ReferenceEquals(origin.Module, state) || !ReferenceEquals(origin.Globals, dictionary))
            throw new PyNotImplementedError("instance record requires its active module owner");
        return origin;
    }
}

public static partial class PyModules
{
    internal static bool IsActiveRecordOwner(PyCompiledModuleCode code) =>
        Registry.TryGetValue(code.Name, out var registration) && ReferenceEquals(registration.InstanceCode, code);
}

public static partial class PyLexicalClassFactory
{
    // 仅实例路径持有本次执行来源；同步生成器旧路径仍保留原来的写入协议。
    private sealed class InstanceRecordFrame(string name, PyClass shell, ModuleExecutionSource origin)
        : NamedTupleFrame(name, shell)
    {
        internal void CheckOwner()
        {
            var state = (PyModuleInstanceState)origin.Module;
            if (!ReferenceEquals(origin, PyModuleInstances.RequireRecordOwner(state)))
                throw Unsupported("instance record definition moved between module activations");
        }
    }

    private static bool PlainKeys(PyDict dictionary)
    {
        foreach (object? key in dictionary.Keys)
            if (key is not string) return false;
        return true;
    }

    private static object PrepareRecord(string name, string qualname, PyModuleExecutionContext context, object? root)
    {
        var origin = PyModuleInstances.RequireRecordOwner(context.State);
        if (name != qualname || context.Builtins is not PyDict builtins || !PlainKeys(builtins)
            || !PlainKeys(context.State.NativeGlobals!)
            || !PyModules.TryCached("typing", out var typing)
            || !typing.IsNativeRegistration || typing.State != 2 || typing.Name != "typing"
            || !PyTypingNamedTuple.IsRoot(root))
            throw Unsupported("instance record requires native typing.NamedTuple");
        // __build_class__ 已由外层守卫消费。此处只使用冻结的基和类定义捕获，不重取 builtins。
        var shell = PyTypingNamedTuple.BeginLexical(name, root, context);
        return new InstanceRecordFrame(name, shell, origin);
    }
}

internal static partial class PyTypingNamedTuple
{
    // 先核实原始 mro_entries 和当前 typing 槽，再按 class 语义回退到捕获的 builtins。
    internal static PyClass BeginLexical(string name, object? originalBase, PyModuleExecutionContext context)
    {
        ValidateDefinitionRoot(originalBase);
        return BeginChecked(name, originalBase!, PyModuleInstances.LoadName(context, "__name__"));
    }
}

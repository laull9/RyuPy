// 类域函数的实例提供方：定义刚写入时核验注册/本次执行/真实函数；消费时只认当前已完成代的私有记录。
using System;

namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    internal static bool OwnsNativeFunctionState(PyModule module, PyCompiledModuleCode code, PyModuleInstanceState state) =>
        !code.StockEntry && !code.StockModule && !code.IsPackage && code.Name != "__main__"
        && state.NativeGlobals is not null && state.ForeignGlobals is null && state.ForeignModule is null
        && ReferenceEquals(state.Code, code) && States.TryGetValue(module, out var owner) && ReferenceEquals(owner, state);
}

public static partial class PyModules
{
    internal static void PublishInstancePlainDefinition(ModuleExecutionSource owner, CompiledCodeSource source,
        string name, PyFunction value)
    {
        // 手动/定向 loader 执行仍照常写字典，但不是一次默认注册导入，不能取代其中的签发实物。
        if (owner.InstanceContext is not { RegisteredImport: true } context
            || !ReferenceEquals(context.Builtins, PyModuleBuiltins.Default)
            || value.Body.Target is PyFunctionOwner captured && !ReferenceEquals(captured.Context.Builtins, PyModuleBuiltins.Default)) return;
        if (PyProvider.Current is not null || !source.IsInstance || !ReferenceEquals(owner.Module, context.State)
            || !Cache.TryGetValue(source.InitialName, out var module) || module.Name != source.InitialName
            || module.State != 1 || module.IsNativeRegistration || module.ForeignObject is not null
            || !Registry.TryGetValue(source.InitialName, out var registration) || registration.NativeRegistration
            || registration.InstanceCode is not { } code || code.Name != source.InitialName
            || !PyModuleInstances.OwnsNativeFunctionState(module, code, context.State)
            || !MatchesInstanceFunction(value, source, name, context)
            || !context.State.TryGet(name, out var slot) || !ReferenceEquals(slot, value))
            throw InvalidLinked();
        if (!LinkedRegistry.Active.TryGetValue(module, out var active))
        {
            active = new LinkedExecution(owner, registration);
            LinkedRegistry.Active.Add(module, active);
        }
        if (!ReferenceEquals(active.Owner, owner) || !ReferenceEquals(active.Registration, registration))
            throw InvalidLinked();
        active.Functions ??= new(StringComparer.Ordinal);
        if (!active.Functions.TryAdd(name, value)) throw InvalidLinked();
    }

    private static bool IsCommittedInstancePlainDefinition(PyModule module, Registration registration,
        LinkedExecution execution, string expected, string declaration, PyFunction value) =>
        registration.InstanceCode is { } code && code.Name == expected
        && execution.Owner.InstanceContext is { RegisteredImport: true } context
        && execution.Owner.Source is { IsInstance: true } source && source.InitialName == expected
        && ReferenceEquals(execution.Owner.Module, context.State)
        && PyModuleInstances.OwnsNativeFunctionState(module, code, context.State)
        && MatchesInstanceFunction(value, source, declaration, context)
        && execution.Functions is { } defs && defs.TryGetValue(declaration, out var signed) && ReferenceEquals(signed, value);

    private static bool MatchesInstanceFunction(PyFunction value, CompiledCodeSource source, string name, PyModuleExecutionContext context) =>
        value.Body.Target is PyFunctionOwner actual && ReferenceEquals(actual.Context, context)
        && PyFunctionDefinition.MatchesDeclaration(value.Signature, source, name);
}

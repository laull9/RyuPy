// 只有失败后再初始化才需隔离。未发布的旧源仍可按原合同重试；成功和实例路径均不隔离。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;
public static partial class PyModules
{
    // 用实际访问静态槽的委托身份，而非公开名称或易更换的注册记录。弱键不永久留住宿主/程序集。
    private static readonly ConditionalWeakTable<object, Dictionary<PyModuleGet, string>> FailedGetterOwners = new();
    private static volatile bool hasFailedGetter;
    private const string FailedGeneration = "retry of an observed failed static module requires independent execution state";
    private const string FailedCallable = "retry of a failed static module with unproven callable ownership requires independent execution state";
    internal static PyModule ReturnedModule(PyModule module)
    {
        if (module.State == 1) module.ReturnedDuringInitialization = true;
        return module;
    }
    private static object GetterOwner(PyModuleGet getter) =>
        getter.Target ?? (object?)getter.Method.DeclaringType ?? getter.Method;
    private static bool OrdinaryLegacy(Registration registration) =>
        registration.MetadataEnabled && registration.InstanceCode is null && !registration.NativeRegistration
        && registration.ResourceLocation is { IsPackage: false, Kind: 0 or 1 or 2 };
    private static void RejectFailedGeneration(Registration registration)
    {
        if (hasFailedGetter && registration.InstanceCode is null
            && FailedGetterOwners.TryGetValue(GetterOwner(registration.Get), out var getters)
            && getters.TryGetValue(registration.Get, out string? reason))
            throw new PyNotImplementedError(reason);
    }
    private static void RecordFailedGeneration(string name, PyModule module, Registration registration)
    {
        if (name == "__main__" || PyProvider.Current is not null
            || !(module.ReturnedDuringInitialization || registration.GuardsCallableGeneration)
            || !registration.GuardsFailedGeneration || !OrdinaryLegacy(registration)) return;
        FailedGetterOwners.GetOrCreateValue(GetterOwner(registration.Get))[registration.Get] =
            module.ReturnedDuringInitialization ? FailedGeneration : FailedCallable;
        hasFailedGetter = true;
    }
}

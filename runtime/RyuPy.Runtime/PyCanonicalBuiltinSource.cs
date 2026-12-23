#if NATIVE_COMPILE_UNITS
// 仅真正冷注册的原始 getter 和实际缓存模块签发本次对象身份；同名/公开元数据不能冒充。
using System;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    private static Registration? CanonicalCodeBuiltinRegistration;
    private static WeakReference<PyModule>? CanonicalCodeBuiltinInstance;
    private static object? CanonicalCodeBuiltinGet(string key) =>
        PyModuleBuiltins.Default.TryGet(key,out var value)?value
        : PyModuleBuiltins.IsUnsupported(key)
            ? throw new PyNotImplementedError($"builtin '{key}' is not implemented")
            : throw new PyAttributeError($"module 'builtins' has no attribute '{key}'");

    internal static void RegisterCanonicalBuiltinSource()
    {
        RegisterNativeLazy("builtins","","",static()=>{},CanonicalCodeBuiltinGet,
            static(_,_,_)=>throw new PyNotImplementedError("rebinding the builtins module is not supported"));
        CanonicalCodeBuiltinRegistration=Registry["builtins"];
    }
    private static void RecognizeCanonicalBuiltinInstance(Registration registration,PyModule module)
    {
        if(ReferenceEquals(registration,CanonicalCodeBuiltinRegistration)
            && registration.NativeRegistration && registration.Get==CanonicalCodeBuiltinGet
            && Cache.TryGetValue("builtins",out var cached)&&ReferenceEquals(cached,module))
            CanonicalCodeBuiltinInstance=new(module);
    }
    internal static bool IsCanonicalCodeBuiltinReceiver(object? receiver,string attribute)
    {
        if(PyProvider.Current is not null || receiver is not PyModule module || CanonicalCodeBuiltinRegistration is null
            || !Registry.TryGetValue("builtins",out var registration) || !ReferenceEquals(registration,CanonicalCodeBuiltinRegistration)
            || registration.Get!=CanonicalCodeBuiltinGet || registration.InstanceCode is not null
            || !Cache.TryGetValue("builtins",out var cached) || CanonicalCodeBuiltinInstance is not { } issued || !issued.TryGetTarget(out var original))
            return false;
        return MatchesCanonicalCodeBuiltinReceiver(module,cached,original,attribute);
    }
    internal static bool MatchesCanonicalCodeBuiltinReceiver(PyModule receiver,PyModule cached,PyModule original,string attribute) =>
        ReferenceEquals(receiver,cached)&&ReferenceEquals(receiver,original)&&receiver.IsNativeRegistration
        &&receiver.State==2&&receiver.ForeignObject is null&&receiver.MatchesCanonicalCodeGetter(CanonicalCodeBuiltinGet)
        &&!receiver.DynamicAttributes.ContainsKey(attribute);
}
#endif

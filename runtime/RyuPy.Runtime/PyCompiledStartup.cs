// 编译产品的基础启动ABI；不引用inspect工厂，原宿主Initialize/Register继续完整登记。
namespace RyuPy.Runtime;

public static partial class PySystem
{
    /// <summary>driver已冻结无inspect需求时使用；真实argv、sys、流与其它模块保持原初始化。</summary>
    public static void InitializeCompiledBase(string sourceName, string[] args)
    {
        InitializeState(sourceName, args);
        PyNativeModules.RegisterBase();
    }

    /// <summary>实验静态根：仅新产品的Fresh入口；不注册未选模块或安装SQLite resolver。</summary>
    public static void InitializeClosedNativeCore(string sourceName, string[] args)
    {
        if (_sys is not null || !PyModules.FreshClosedRegistration) throw new PyRuntimeError("closed native registration requires a fresh system");
        PyNativeModules.BeginClosedRegistration();
        InitializeStateCore(sourceName, args);
        PyNativeModules.RegisterClosedCore();
    }

    /// <summary>只允许生成初始化wrapper在封口前静态调用，不扩大Python导入权限。</summary>
    public static void RegisterClosedNativeMath() => PyNativeModules.RegisterClosedMath();

    /// <summary>入口在任何用户初始化前完成注册；不支持混合或重复宿主启动。</summary>
    public static void FinishClosedNativeRegistration() => PyNativeModules.SealClosedRegistration();
}

// 此holder只由旧完整登记路径引用；不能让基础入口的类型初始化间接保留inspect可达图。
internal static class PyNativeInspectRegistration
{
    private static bool registered;
    internal static void Ensure()
    {
        if (registered) return;
        PyInspectModule.Register();
        registered = true;
    }
}

// 新多组计划的独立ABI。生成Static MethodRef必须由实际编译证书选择；旧入口不走此路径。
namespace RyuPy.Runtime;

public static partial class PySystem
{
    /// <summary>真实新多组静态计划只从Fresh core开始。</summary>
    public static void InitializeClosedNativeCorePlan(string sourceName, string[] args)
    {
        InitializeClosedNativeCore(sourceName, args);
        PyNativeModules.BeginClosedGroupedPlan();
    }

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanMath() => PyNativeModules.RegisterClosedPlanMath();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanRegexTextWrap() => PyNativeModules.RegisterClosedPlanRegexTextWrap();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanCollections() => PyNativeModules.RegisterClosedPlanCollections();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanTypes() => PyNativeModules.RegisterClosedPlanTypes();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanFunctools() => PyNativeModules.RegisterClosedPlanFunctools();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanContextTyping() => PyNativeModules.RegisterClosedPlanContextTyping();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanFuture() => PyNativeModules.RegisterClosedPlanFuture();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanDateTime() => PyNativeModules.RegisterClosedPlanDateTime();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanString() => PyNativeModules.RegisterClosedPlanString();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanWarnings() => PyNativeModules.RegisterClosedPlanWarnings();

    /// <summary>在真实多组计划中按顺序登记该完整原生能力。</summary>
    public static void RegisterClosedNativePlanOs() => PyNativeModules.RegisterClosedPlanOs();

    /// <summary>核新启动期真实registry与选定的静态mask；不授权运行期动态导入。</summary>
    public static void FinishClosedNativeRegistrationPlan(int expectedMask) => PyNativeModules.SealClosedGroupedPlan(expectedMask);
}

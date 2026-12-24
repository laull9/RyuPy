// 显式多组启动前置：只核启动期registry对象与实际原registrar顺序；不授源码执行/导入权限。
namespace RyuPy.Runtime;

public static partial class PyNativeModules
{
    private static int groupedMask;

    internal static void BeginClosedGroupedPlan()
    {
        // 使用不同打开状态4；原Core/Math入口的检查与成本不变。
        if (closedState != 1 || !closedCore || closedMath || groupedMask != 0 || PyProvider.Current is not null)
            throw new PyRuntimeError("closed grouped registration requires the fresh core");
        closedState = 3;
        PyModules.BeginClosedNativeRegistrySnapshot();
        groupedMask = 1;
        closedState = 4;
    }

    private static void BeginClosedGroup(int bit, int dependencies, string[] names)
    {
        if (closedState != 4 || groupedMask >= bit || (groupedMask & dependencies) != dependencies || PyProvider.Current is not null)
            throw new PyRuntimeError("closed native registrar order or dependencies do not match");
        PyModules.RequireClosedNativeRegistryUnchanged(names);
        closedState = 3;
    }

    private static void EndClosedGroup(int bit, string[] names)
    {
        PyModules.CommitClosedNativeRegistryGroup(names);
        groupedMask |= bit;
        closedState = 4;
    }

    internal static void RegisterClosedPlanMath()
    {
        string[] names = ["math"];
        BeginClosedGroup(2, 1, names);
        RegisterMath();
        EndClosedGroup(2, names);
    }

    internal static void RegisterClosedPlanRegexTextWrap()
    {
        string[] names = ["re", "textwrap"];
        BeginClosedGroup(4, 1, names);
        RegisterRegexTextWrap();
        EndClosedGroup(4, names);
    }

    internal static void RegisterClosedPlanCollections()
    {
        string[] names = ["collections", "collections.abc"];
        BeginClosedGroup(8, 1, names);
        RegisterCollections();
        EndClosedGroup(8, names);
    }

    internal static void RegisterClosedPlanTypes()
    {
        string[] names = ["types"];
        BeginClosedGroup(16, 1, names);
        RegisterTypes();
        EndClosedGroup(16, names);
    }

    internal static void RegisterClosedPlanFunctools()
    {
        string[] names = ["functools"];
        BeginClosedGroup(32, 1, names);
        RegisterFunctools();
        EndClosedGroup(32, names);
    }

    internal static void RegisterClosedPlanContextTyping()
    {
        string[] names = ["contextlib", "typing"];
        BeginClosedGroup(64, 9, names);
        RegisterContextTyping();
        EndClosedGroup(64, names);
    }

    internal static void RegisterClosedPlanFuture()
    {
        string[] names = ["__future__"];
        BeginClosedGroup(128, 1, names);
        RegisterFuture();
        EndClosedGroup(128, names);
    }

    internal static void RegisterClosedPlanDateTime()
    {
        string[] names = ["datetime"];
        BeginClosedGroup(256, 1, names);
        RegisterDateTime();
        EndClosedGroup(256, names);
    }

    internal static void RegisterClosedPlanString()
    {
        string[] names = ["string"];
        BeginClosedGroup(512, 1, names);
        RegisterString();
        EndClosedGroup(512, names);
    }

    internal static void RegisterClosedPlanWarnings()
    {
        string[] names = ["warnings"];
        BeginClosedGroup(1024, 1, names);
        RegisterWarnings();
        EndClosedGroup(1024, names);
    }

    internal static void RegisterClosedPlanOs()
    {
        string[] names = ["os", "os.path"];
        BeginClosedGroup(2048, 1, names);
        RegisterOs();
        EndClosedGroup(2048, names);
    }

    internal static void SealClosedGroupedPlan(int expectedMask)
    {
        // 旧core/math产品不走此路径；外部错误mask不授予新的组合。
        if (closedState != 4 || groupedMask != expectedMask || (groupedMask & ~3) == 0 || PyProvider.Current is not null)
            throw new PyRuntimeError("closed native registrar mask does not match");
        PyModules.FinishClosedNativeRegistrySnapshot();
        closedState = 2;
    }
}

// 认证的 Legacy 控制流叶子发布收据。复用模块的现有发布日志，不改变普通写入热路径。
namespace RyuPy.Runtime;

public static partial class PyModules
{
    private static bool MatchesFlowSource(PyModule module, string name)
        => LegacySource(module, name) && Registry.TryGetValue(name, out var registration)
            && module.MatchesLegacyRegistration(registration.Init, registration.Get, registration.Set);

    /// <summary>仅在实际注册的模块初始化入口开启本代发布收据。</summary>
    public static void OpenFlowStar(string owner)
        => OpenFlowStarCore(owner, false);

    /// <summary>只为实际使用普通隐藏键扩展的源码开启保留协议写入守卫。</summary>
    public static void OpenHiddenFlowStar(string owner)
        => OpenFlowStarCore(owner, true);

    /// <summary>真实急切注解源码及其认证中转专用发布收据；不能与其它流混用。</summary>
    public static void OpenAnnotationFlowStar(string owner)
        => OpenFlowStarCore(owner, false, true);

    private static bool OrdinaryDeletionFlowOwner(string name) => !name.Contains('.') && Registry.TryGetValue(name,out var r)
        && r.Package.Length == 0 && r.ResourceLocation is {IsPackage:false} && r.MetadataEnabled && r.InstanceCode is null && !r.NativeRegistration;

    /// <summary>真实删除重插普通源的本代收据；旧流不因此记录删除。</summary>
    public static void OpenDeletionFlowStar(string owner)
    {
        if (!OrdinaryDeletionFlowOwner(owner)) throw UnsupportedStar("deletion flow owner");
        OpenFlowStarCore(owner,false,false,true);
    }

    private static void OpenFlowStarCore(string owner, bool hidden, bool annotation = false, bool deletion = false)
    {
        if (PyProvider.Current is not null || !Cache.TryGetValue(owner, out var module) || module.State != 1
            || !MatchesFlowSource(module, owner) || module.Publications is not null)
            throw UnsupportedStar("flow source initialization ownership");
        module.Publications = new FacadeLog(flow: true, hiddenFlow: hidden, annotationFlow: annotation, deletionFlow: deletion);
    }

    // 使用运行时实际模块 metadata/身份/字典、查找和星号协议；与 HIR RESERVED 同步。
    private static bool HiddenFlowProtocolName(string name) => PyModuleMetadata.IsName(name) || name is
        "__all__" or "__annotations__" or "__builtins__" or "__class__" or "__delattr__" or "__dict__" or
        "__dir__" or "__doc__" or "__file__" or "__getattr__" or "__getattribute__" or "__init__" or
        "__name__" or "__new__" or "__package__" or "__repr__" or "__setattr__";

    /// <summary>在编译器确认的公开槽真实写入后记录该键首次插入位置。</summary>
    public static void RecordFlowStar(string owner, string key)
    {
        if (!Cache.TryGetValue(owner, out var module) || module.State is not (1 or 2)
            || !MatchesFlowSource(module, owner) || module.Publications is not { Flow: true } receipt)
            throw UnsupportedStar("flow publication ownership");
        receipt.Record(key);
    }

    /// <summary>仅在真实删除检查和绑定位/哨兵清除均成功后发出；活getter必须确实未绑定。</summary>
    public static void RecordDeletionFlowStar(string owner,string key)
    {
        if (key.StartsWith('_') || !OrdinaryDeletionFlowOwner(owner) || !Cache.TryGetValue(owner,out var module) || module.State != 1
            || !MatchesFlowSource(module,owner) || module.Publications is not {DeletionFlow:true} receipt
            || ReadStar(module,key,out _))
            throw UnsupportedStar("deletion flow binding or ownership");
        receipt.RemovePublished(key);
    }
}

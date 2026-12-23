// 认证的 Legacy 控制流叶子发布收据。复用模块的现有发布日志，不改变普通写入热路径。
namespace RyuPy.Runtime;

public static partial class PyModules
{
    private static bool MatchesFlowSource(PyModule module, string name)
        => LegacySource(module, name) && Registry.TryGetValue(name, out var registration)
            && module.MatchesLegacyRegistration(registration.Init, registration.Get, registration.Set);

    /// <summary>仅在实际注册的模块初始化入口开启本代发布收据。</summary>
    public static void OpenFlowStar(string owner)
    {
        if (PyProvider.Current is not null || !Cache.TryGetValue(owner, out var module) || module.State != 1
            || !MatchesFlowSource(module, owner) || module.Publications is not null)
            throw UnsupportedStar("flow source initialization ownership");
        module.Publications = new FacadeLog(flow: true);
    }

    /// <summary>在编译器确认的公开槽真实写入后记录该键首次插入位置。</summary>
    public static void RecordFlowStar(string owner, string key)
    {
        if (!Cache.TryGetValue(owner, out var module) || module.State is not (1 or 2)
            || !MatchesFlowSource(module, owner) || module.Publications is not { Flow: true } receipt)
            throw UnsupportedStar("flow publication ownership");
        receipt.Record(key);
    }
}

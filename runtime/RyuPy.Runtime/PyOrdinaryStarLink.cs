// 独立普通模块星号边：启动时只冻结登记，实际语句处验证上下文并执行一次普通 import。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    private static ConditionalWeakTable<PyCompiledModuleCode, PyDynamicStarTransfer>? ordinaryStars;

    /// <summary>仅在普通源与目标都未初始化时捕获唯一双端点。</summary>
    public static void BindOrdinaryStar(string owner, string source)
    {
        var edge = new PyDynamicStarTransfer(owner, source);
        ordinaryStars ??= new();
        if (!ordinaryStars.TryAdd(edge.Owner, edge))
            throw PyDynamicStarTransfer.Refuse("duplicate registered edge");
    }

    /// <summary>通过已冻结的双端点执行实际 import，再按运行期有序导出名单写入目标。</summary>
    public static void ImportOrdinaryStar(object context, string owner, string source)
    {
        var code = PyModules.StarCode(owner, "", false);
        if (ordinaryStars is null || !ordinaryStars.TryGetValue(code, out var edge))
            throw PyDynamicStarTransfer.Refuse("no registered edge");
        edge.Import(context, source);
    }
}

// 实验视图族只校验冷构造权限。C3、slots、抽象方法、类 cell 和发布仍走现有的通用实现。
using System;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>从稳定导入冻结的基值建立未发布的普通视图；不重新读取用户命名空间。</summary>
    public static object PrepareNativeViewClass(string name, object?[] bases, string plan)
    {
        if (PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource { Source.IsInstance: false } owner
            || owner.NativeViewBases?.ContainsKey(name) == true)
            throw ViewError();

        // 只认内部根对象，不信任可改写的类名、模块名、导出值或结构相似的用户类型。
        if (plan.StartsWith("local:", StringComparison.Ordinal))
        {
            if (bases is not [PyClass parent] || owner.NativeViewBases is not { } views
                || !views.TryGetValue(plan[6..], out var expected) || !ReferenceEquals(parent, expected)
                || !parent.IsCompletedOrdinaryLexicalBase || parent.HasForeignHierarchy)
                throw ViewError();
        }
        else
        {
            if (!plan.StartsWith("abc:", StringComparison.Ordinal)) throw ViewError();
            string[] roots = plan[4..].Split(',');
            if (roots.Length != bases.Length || roots.Length is < 1 or > 2) throw ViewError();
            for (int i = 0; i < roots.Length; i++)
                if (roots[i] is not ("Mapping" or "Set") || (i != 0 && roots[i] == roots[0])
                    || !ReferenceEquals(bases[i], PyAbc.RootType(roots[i]))) throw ViewError();
        }
        var result = new PyClass(name);
        result.PrepareMultipleBases(bases);
        PyClassNamespaceMetadata.Capture(result);
        result.StageNativeBase(owner, name, bases, view: true);
        return result;
    }

    private static PyNotImplementedError ViewError() =>
        new("native view requires the ordered canonical ABCs or a committed local view from this execution");
}

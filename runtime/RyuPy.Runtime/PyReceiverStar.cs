// 显式普通Instance接收站点；冷注册、执行代际、实际模块对象和唯一D逐项验证。
using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    private sealed record ReceiverSite(PyCompiledModuleCode Source, long Start, long End);
    private sealed class ReceiverPlan
    {
        internal readonly List<ReceiverSite> Sites = new();
    }
    private sealed class ReceiverCursor
    {
        internal long Next;
        internal bool BusyOrFailed;
    }
    private static readonly ConditionalWeakTable<PyCompiledModuleCode, ReceiverPlan> receiverPlans = new();
    private static readonly ConditionalWeakTable<PyCompiledModuleCode, object> receiverSources = new();
    private static readonly ConditionalWeakTable<PyModuleInstanceState, ReceiverCursor> receiverCursors = new();

    private static PyNotImplementedError ReceiverRefuse(string why) => new("ordinary receiver star: " + why);

    /// <summary>冷取两端已实际注册的不可变代码；真实生成execute代理必须完全一致。</summary>
    public static void BindReceiverStarSite(string owner, PyModuleExecute ownerExecute,
        long ordinal, long start, long end, string source, PyModuleExecute sourceExecute)
    {
        if (PyProvider.Current is not null || owner == source || owner == "__main__" || source == "__main__"
            || owner.Length == 0 || source.Length == 0 || owner.Contains('.') || source.Contains('.')
            || start < 0 || end <= start || PyModules.TryCached(owner, out _) || PyModules.TryCached(source, out _))
            throw ReceiverRefuse("expected cold ordinary endpoints");
        var dst = PyModules.StarCode(owner, "", false);
        var src = PyModules.StarCode(source, "", false);
        if (!dst.Execute.Equals(ownerExecute) || !src.Execute.Equals(sourceExecute)
            || receiverSources.TryGetValue(dst, out _) || receiverPlans.TryGetValue(src, out _))
            throw ReceiverRefuse("different code or endpoint roles");
        var plan = receiverPlans.GetValue(dst, static _ => new ReceiverPlan());
        if (ordinal != plan.Sites.Count || (ordinal != 0 && plan.Sites[^1].End > start))
            throw ReceiverRefuse("duplicate or out of order site");
        receiverSources.GetValue(src, static _ => new object());
        plan.Sites.Add(new ReceiverSite(src, start, end));
    }

    /// <summary>真实初始化语句的一次普通绝对导入；失败保留此前写入，不能消费下个站点。</summary>
    public static void ImportReceiverStar(object context, string owner, long ordinal,
        long start, long end, string source)
    {
        var execution = Context(context);
        if (PyProvider.Current is not null || !execution.RegisteredImport
            || !ReferenceEquals(execution.Builtins, PyModuleBuiltins.Default)
            || execution.State.Code is not { } dstCode || dstCode.Name != owner
            || !receiverPlans.TryGetValue(dstCode, out var plan)
            || ordinal < 0 || ordinal >= plan.Sites.Count)
            throw ReceiverRefuse("invalid execution or site");
        var site = plan.Sites[(int)ordinal];
        if (site.Start != start || site.End != end || site.Source.Name != source
            || !ReferenceEquals(site.Source, PyModules.StarCode(source, "", false)))
            throw ReceiverRefuse("wrong source site");
        var cursor = receiverCursors.GetValue(execution.State, static _ => new ReceiverCursor());
        if (cursor.BusyOrFailed || cursor.Next != ordinal)
            throw ReceiverRefuse("wrong initialization generation or order");
        cursor.BusyOrFailed = true;
        var dst = ReceiverGlobals(dstCode, execution.State, null);
        ImportGuard(context);
        var loaded = PyModules.Import(source);
        // Import可能执行真实用户代码。重新核验同一目标字典、两端注册和实际cache。
        if (PyProvider.Current is not null || !ReferenceEquals(dst, ReceiverGlobals(dstCode, execution.State, null)))
            throw ReceiverRefuse("changed destination generation");
        var src = ReceiverGlobals(site.Source, null, loaded);
        if (ReferenceEquals(dst, src)) throw ReceiverRefuse("namespace alias");
        if (src.TryGet("__all__", out var all))
        {
            if (all is PyList list && list.GetType() == typeof(PyList))
                for (int i = 0; i < list.Count; i++) Publish(list.GetItem((long)i), true);
            else if (all is PyTuple tuple && tuple.GetType() == typeof(PyTuple))
                foreach (var key in tuple.Items) Publish(key, true);
            else throw ReceiverRefuse("expected exact native list or tuple for __all__");
        }
        else
        {
            // Python隐式导出顺序来自真实有序字典快照；不提前猜测源键集。
            foreach (var key in src.Keys.ToArray()) Publish(key, false);
        }
        cursor.Next++;
        cursor.BusyOrFailed = false;

        void Publish(object? raw, bool explicitlyNamed)
        {
            if (raw is PyStringInstance or IPyForeignObject || raw is PyInstance { ForeignInstance: not null })
                throw ReceiverRefuse("unsupported string or foreign export key");
            if (raw is not string key)
                throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError(
                    $"{(explicitlyNamed ? "Item" : "Key")} in {source}.{(explicitlyNamed ? "__all__" : "__dict__")} must be str, not {PyRepr.TypeName(raw)}"));
            if (!explicitlyNamed && key.StartsWith('_')) return;
            if (ReceiverProtocolKey(key)) throw ReceiverRefuse("export would alter module protocol");
            // 名单成员在执行到它时才读取；无预验证/回滚，错误留下真实前缀。
            var value = loaded.GetAttr(key);
            if (!dst.TryGet(key, out var prior) || NeedsStarWrite(prior, value))
                dst.Set(key, value);
        }
    }

    private static bool ReceiverProtocolKey(string key) => PyModuleMetadata.IsName(key)
        || key is "__name__" or "__package__" or "__file__" or "__builtins__" or "__dict__"
            or "__class__" or "__getattr__" or "__dir__" or "__all__" or "__doc__"
            or "__annotations__" or "__annotate__" or "__import__" or "__initializing__";

    private static PyDict ReceiverGlobals(PyCompiledModuleCode code, PyModuleInstanceState? active, PyModule? expected)
    {
        // 原实例合同验证当前code、cache、active/completed、原spec、普通严格string字典。
        var dict = StarGlobals(code, active);
        if (!PyModules.TryCached(code.Name, out var module) || (expected is not null && !ReferenceEquals(module, expected))
            || module.Metadata is not { } meta || dict.TryGet("__class__", out _) || dict.TryGet("__dir__", out _)
            || !dict.TryGet("__loader__", out var loader) || !ReferenceEquals(loader, meta.Initial("__loader__"))
            || !dict.TryGet("__cached__", out var cached) || !ReferenceEquals(cached, meta.Initial("__cached__"))
            || !dict.TryGet("__file__", out var file) || file is not string located || located != code.File
            || !dict.TryGet("__builtins__", out var builtins) || !ReferenceEquals(builtins, PyModuleBuiltins.Default))
            throw ReceiverRefuse("changed code, cache or module metadata");
        return dict;
    }
}

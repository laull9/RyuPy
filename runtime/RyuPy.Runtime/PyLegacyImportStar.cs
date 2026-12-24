// 受限源码叶子的 IMPORT_STAR：只使用原 Legacy 槽，拒绝非同一编译域、动态形状与初始化中的来源。
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;

public static partial class PyModules
{
    /// <summary>只接编译期认证的普通模块；绝不把星号导入降成可尝试子模块的 ImportAttr。</summary>
    public static void ImportStar(string owner, string module, string package, bool explicitNames, object[] names)
        => ImportStarCore(owner, module, package, explicitNames, names, false);

    /// <summary>已证明各分支键顺序的来源；实际发布收据是额外必要条件，不能退回旧静态 ABI。</summary>
    public static void ImportFlowStar(string owner, string module, string package, bool explicitNames, object[] names)
        => ImportStarCore(owner, module, package, explicitNames, names, true);

    /// <summary>仅消费隐藏键扩展发行的同一实际来源收据，不能退回旧 flow。</summary>
    public static void ImportHiddenFlowStar(string owner, string module, string package, bool explicitNames, object[] names)
        => ImportStarCore(owner, module, package, explicitNames, names, true, true);

    /// <summary>实际急切注解来源只能由匹配的新模式收据消费。</summary>
    public static void ImportAnnotationFlowStar(string owner, string module, string package, bool explicitNames, object[] names)
        => ImportStarCore(owner, module, package, explicitNames, names, true, false, true);

    /// <summary>只消费已认证普通直接源的删除重插收据，不借旧流或包语义。</summary>
    public static void ImportDeletionFlowStar(string owner, string module, string package, bool explicitNames, object[] names)
    {
        if (package.Length != 0 || explicitNames || !OrdinaryDeletionFlowOwner(owner) || !OrdinaryDeletionFlowOwner(module)
            || !Cache.TryGetValue(owner,out var target) || ReadStar(target,"__path__",out _))
            throw UnsupportedStar("deletion flow requires ordinary top-level owners");
        ImportStarCore(owner,module,package,explicitNames,names,true,false,false,true);
    }

    private static void ImportStarCore(string owner, string module, string package, bool explicitNames, object[] names, bool flow, bool hiddenFlow = false, bool annotationFlow = false, bool deletionFlow = false)
    {
        if (!Cache.TryGetValue(owner, out PyModule? target) || target.State != 1
            || !LegacySource(target, owner) || PyProvider.Current is not null)
            throw UnsupportedStar("target is not a running legacy module");
        if (package.Length != 0 && (!ReadStar(target, "__package__", out object? current)
            || current is not string original || original != package))
            throw UnsupportedStar("relative package changed");
        PyModule source = Import(module);
        if (!LegacySource(source, module) || source.State != 2 || ReferenceEquals(source, target)
            || ReadStar(source, "__getattr__", out _))
            throw UnsupportedStar("expected a fully initialized plain source module");
        if (flow)
        {
            PublishLegacyFlow(source, target, module, owner, explicitNames, names, hiddenFlow, annotationFlow, deletionFlow);
            return;
        }
        if (source.Publications is { } log)
        {
            if (log.Flow) throw UnsupportedStar("flow source requires its dedicated receipt");
            if (!ReadStar(source, "__path__", out var path) || source.Metadata?.SearchPathUnchanged(path) != true
                || ReadStar(source, "__all__", out var sequence) != explicitNames)
                throw UnsupportedStar("package export protocol changed");
            if (explicitNames) log.PublishExplicit(source, target, names, sequence);
            else log.Publish(source, target, names);
            return;
        }
        if (ReadStar(source, "__path__", out _)) throw UnsupportedStar("expected a fully initialized plain source module");
        bool hasAll = ReadStar(source, "__all__", out object? exports);
        if (explicitNames != hasAll) throw UnsupportedStar("__all__ presence changed");
        if (hasAll)
        {
            // 普通 list/tuple 逐项校验，保留重复项和私名；只读快照不信任发生过修改的静态字面量。
            if (exports is PyList list && list.Count == names.Length)
            {
                for (int i = 0; i < names.Length; i++)
                    CheckStarName(list.GetItem(i), names[i]);
            }
            else if (exports is PyTuple tuple && tuple.GetType() == typeof(PyTuple) && tuple.Length == names.Length)
            {
                for (int i = 0; i < names.Length; i++)
                    CheckStarName(tuple.Items[i], names[i]);
            }
            else throw UnsupportedStar("__all__ shape changed");
        }
        else
        {
            foreach (string key in source.DynamicAttributes.Keys)
                if (!key.StartsWith('_')) throw UnsupportedStar("additional dynamic public attribute");
            // 没有 __getattr__ 的普通槽才可先确认整个隐式键集，避免缺失槽被误报为显式缺项。
            // 每个 getter 只读一次；不能证明形状时，在发布任何目标值前拒绝。
            var values = new object?[names.Length];
            for (int i = 0; i < names.Length; i++)
                if (!ReadStar(source, (string)names[i], out values[i]))
                    throw UnsupportedStar("unbound implicit public slot");
            for (int i = 0; i < names.Length; i++) target.SetAttr((string)names[i], values[i]);
            return;
        }
        // 显式 __all__ 逐项活读后写真实槽。缺失属性原样抛出，先前的绑定不回滚。
        foreach (string name in names) target.SetAttr(name, source.GetAttr(name));
    }

    // 两条真实入口只在实际导入完成后共享原有发布检查；旧ABI的条件与写入顺序不变。
    private static void PublishLegacyFlow(PyModule source, PyModule target, string module, string owner,
        bool explicitNames, object[] names, bool hiddenFlow, bool annotationFlow, bool deletionFlow = false)
    {
        if (explicitNames || PyProvider.Current is not null || target.State != 1
            || source.Publications is not { Flow: true } receipt || receipt.HiddenFlow != hiddenFlow
            || receipt.AnnotationFlow != annotationFlow || receipt.DeletionFlow != deletionFlow
            || source.ReturnedDuringInitialization || !MatchesFlowSource(source, module)
            || !MatchesFlowSource(target, owner) || !Cache.TryGetValue(owner, out var liveTarget)
            || !ReferenceEquals(target, liveTarget) || ReadStar(source, "__path__", out _)
            || ReadStar(source, "__all__", out _))
            throw UnsupportedStar("unverified flow source or owner");
        receipt.PublishFlow(source, target, names);
    }

    /// <summary>只返回实际初始化中的包对象，不二次 import，不保存值副本。</summary>
    public static object OpenFacade(string owner)
    {
        if (!Cache.TryGetValue(owner, out var target) || target.State != 1 || !LegacySource(target, owner)
            || Registry[owner].ResourceLocation?.IsPackage != true || PyProvider.Current is not null)
            throw UnsupportedStar("expected a running legacy package");
        if (ReadStar(target, "__package__", out var current) && (current is not string name || name != owner))
            throw UnsupportedStar("package identity changed");
        target.Publications ??= new FacadeLog();
        return target;
    }

    internal sealed class FacadeLog(bool flow = false, bool hiddenFlow = false, bool annotationFlow = false, bool deletionFlow = false)
    {
        internal bool Flow { get; } = flow;
        internal bool HiddenFlow { get; } = hiddenFlow;
        internal bool AnnotationFlow { get; } = annotationFlow;
        internal bool DeletionFlow { get; } = deletionFlow;
        private bool protocolChanged;

        // 实际存储按首次公开写入记账。形状不符时在目标发布前拒绝，不猜测顺序。
        internal void PublishFlow(PyModule source, PyModule target, object[] names)
        {
            if (protocolChanged) throw UnsupportedStar(DeletionFlow ? "deletion flow module protocol changed" : AnnotationFlow ? "annotation flow module protocol changed" : "hidden flow module protocol changed");
            if (order.Count != names.Length) throw UnsupportedStar("flow publication count changed");
            var values = new object?[names.Length];
            for (int i = 0; i < names.Length; i++)
            {
                if (names[i] is not string key || key != order[i] || !ReadStar(source, key, out values[i]))
                    throw UnsupportedStar("flow publication order or binding changed");
            }
            foreach (var key in source.DynamicAttributes.Keys)
                if (!key.StartsWith('_')) throw UnsupportedStar("flow dynamic public attribute");
            for (int i = 0; i < names.Length; i++) target.SetAttr((string)names[i], values[i]);
        }
        private readonly HashSet<string> seen = new(StringComparer.Ordinal);
        private readonly List<string> order = [];
        // 子包执行星号导出时尚未挂接的候选键，不是绑定；之后子包的改动不追溯到父包。
        private HashSet<string>? skippedChildren;

        internal void Record(string key)
        {
            // 实际 setter 已成功。元数据前言直接槽写不经过此路径；失败重试新对象新收据。
            if ((HiddenFlow || AnnotationFlow || DeletionFlow) && HiddenFlowProtocolName(key)) protocolChanged = true;
            if (!key.StartsWith('_') && seen.Add(key)) order.Add(key);
        }

        internal void RemovePublished(string key)
        {
            if (!DeletionFlow || key.StartsWith('_') || !seen.Contains(key) || !order.Contains(key))
                throw UnsupportedStar("deletion flow publication missing");
            seen.Remove(key);
            order.Remove(key);
        }

        // 对包的显式名单，CPython 先做 fromlist 查找。缺项可能隐式加载子模块，
        // 所以在写目标前拒绝，而非误用普通叶子的 AttributeError 或替用户执行额外导入。
        internal void PublishExplicit(PyModule source, PyModule target, object[] names, object? sequence)
        {
            var keys = new HashSet<string>(StringComparer.Ordinal);
            foreach (string key in names) keys.Add(key);
            var list = sequence as PyList;
            var tuple = sequence as PyTuple;
            int count = list?.Count ?? (tuple?.GetType() == typeof(PyTuple) ? tuple.Length
                : throw UnsupportedStar("package __all__ shape changed"));
            var items = new (string Name, object? Value)[count];
            var published = new HashSet<string>(StringComparer.Ordinal);
            for (int i = 0; i < count; i++)
            {
                object? item = list is null ? tuple!.Items[i] : list.GetItem(i);
                if (item is not string key || !keys.Contains(key) || !seen.Contains(key)
                    || source.DynamicAttributes.ContainsKey(key) || !ReadStar(source, key, out var value)
                    || (value is PyModule m && (m.State != 2 || !LegacySource(m, m.Name))))
                    throw UnsupportedStar("unverified explicit package export");
                published.Add(key);
                items[i] = (key, value);
            }
            // 允许重排与重复次数改变，但不能让父包的静态候选把被删掉的名字当作已写入。
            if (published.Count != keys.Count) throw UnsupportedStar("package __all__ membership changed");
            foreach (var (key, value) in items) target.SetAttr(key, value);
        }

        internal void Publish(PyModule source, PyModule target, object[] names)
        {
            // 编译图只给出上界。未挂接的候选子模块既不求值也不覆盖目标旧值。
            int tracked = 0;
            foreach (string key in names)
            {
                if (seen.Contains(key)) tracked++;
                else if ((!Registry.ContainsKey(source.Name + "." + key) && skippedChildren?.Contains(key) != true)
                    || ReadStar(source, key, out _))
                    throw UnsupportedStar("untracked package export");
            }
            if (tracked != order.Count) throw UnsupportedStar("unknown package export");
            foreach (var (key, value) in source.DynamicAttributes)
            {
                if (key.StartsWith('_')) continue;
                if (value is not PyModule child || child.State != 2
                    || !LegacySource(child, source.Name + "." + key) || !seen.Contains(key))
                    throw UnsupportedStar("unverified package child");
            }
            var values = new object?[order.Count];
            for (int i = 0; i < order.Count; i++)
            {
                if (!ReadStar(source, order[i], out values[i])) throw UnsupportedStar("missing package export");
                if (values[i] is PyModule m && (m.State != 2 || !LegacySource(m, m.Name)))
                    throw UnsupportedStar("unverified module export");
            }
            if (tracked != names.Length && target.Publications is { } parent)
                foreach (string key in names)
                    if (!seen.Contains(key)) (parent.skippedChildren ??= new(StringComparer.Ordinal)).Add(key);
            for (int i = 0; i < order.Count; i++) target.SetAttr(order[i], values[i]);
        }
    }

    private static bool LegacySource(PyModule module, string name) =>
        module.Name == name && module.ForeignObject is null && !module.IsNativeRegistration &&
        !PyModuleInstances.IsInstance(module) && Registry.TryGetValue(name, out var registration) &&
        registration.MetadataEnabled && registration.InstanceCode is null &&
        Cache.TryGetValue(name, out var cached) && ReferenceEquals(module, cached);

    private static bool ReadStar(PyModule module, string key, out object? result)
    {
        try { result = module.GetAttr(key); return true; }
        catch (PyAttributeError) { result = null; return false; }
    }

    private static void CheckStarName(object? item, object expected)
    {
        if (item is not string name || expected is not string original || name != original)
            throw UnsupportedStar("__all__ item changed");
    }

    private static PyNotImplementedError UnsupportedStar(string reason) =>
        new($"legacy star import: {reason}");
}

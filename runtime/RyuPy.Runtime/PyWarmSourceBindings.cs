// 硬源码直接父子缓存读取证明。只登记编译器实际生成的两个初始化器及本代注册，绝不改变搜索、执行或发布。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

public static partial class PyModules
{
    private sealed record WarmSourcePair(string Parent, Registration Owner);
    private static ConditionalWeakTable<Registration, WarmSourcePair>? WarmSourceBindings;

    /// <summary>由普通硬源码链接器在完成注册、执行正文前签发。无此调用的旧产物、旧 ABI 和外部来源不变。</summary>
    public static void BindWarmSourceChild(string parent, string child, PyModuleInit ownerInit, PyModuleInit childInit)
    {
        int dot = child.LastIndexOf('.');
        if (PyProvider.Current is not null || dot <= 0 || dot == child.Length - 1 || child[..dot] != parent
            || Cache.ContainsKey(parent) || Cache.ContainsKey(child)
            || !Registry.TryGetValue(parent, out var owner) || !Registry.TryGetValue(child, out var target)
            || !Eligible(owner) || !Eligible(target)
            || owner.ResourceLocation is not { IsPackage: true } parentSource || owner.Package != parent
            || target.ResourceLocation is not { } childSource || childSource.Kind != parentSource.Kind
            || target.Package != (childSource.IsPackage ? child : parent)
            || owner.Init != ownerInit || target.Init != childInit)
            return; // 混合/已有缓存保持原路径，不因不能签发而拒绝旧产品。

        var bindings = WarmSourceBindings ??= new();
        if (!bindings.TryGetValue(target, out _)) bindings.Add(target, new(parent, owner));
    }

    private static bool Eligible(Registration reg) =>
        !reg.NativeRegistration && reg.InstanceCode is null && reg.MetadataEnabled && reg.FileBackedByGlobal
        && reg.ResourceLocation is { Kind: 0 or 1 or 2 };

    // 只处理「父属性实际缺失，直接子项在调用前已经完成」；从缓存取值不是再次挂载。
    // 比较当前注册/实例。仅在确实命中的硬源导入上，按 IMPORT_FROM 读取公开 __name__；不读路径、不调用 finder。
    private static bool TryWarmSourceChild(PyModule owner, string parent, string child, out PyModule? result)
    {
        result = null;
        if (WarmSourceBindings is null || PyProvider.Current is not null
            || !Cache.TryGetValue(child, out var target) || target.Name != child || target.State != 2
            || !Registry.TryGetValue(child, out var c) || !WarmSourceBindings.TryGetValue(c, out var proof)
            || proof.Parent != parent || !Registry.TryGetValue(parent, out var p) || !ReferenceEquals(p, proof.Owner)
            || owner.Name != parent || owner.State is not (1 or 2)
            || !Cache.TryGetValue(parent, out var active) || !ReferenceEquals(active, owner)
            || target.ForeignObject is not null || owner.ForeignObject is not null
            || !ResourceLocations.TryGetValue(owner, out var pl) || !ReferenceEquals(pl, p.ResourceLocation)
            || !ResourceLocations.TryGetValue(target, out var cl) || !ReferenceEquals(cl, c.ResourceLocation))
            return false;
        try { if (owner.GetAttr("__name__") is not string current || current != parent) return false; }
        catch (PyAttributeError) { return false; }
        result = target;
        return true;
    }
}

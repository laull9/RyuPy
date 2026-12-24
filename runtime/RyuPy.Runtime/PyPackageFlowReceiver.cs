// 只为实际默认硬源普通包的已证直属相对流覆盖站点绑定注册身份。
// 不给具名导入签发 stamp；不创建模块/代际/公开值缓存，复用已有真实生命周期。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;
public static partial class PyModules
{
    private sealed record PackageFlowReceipt(string SourceName, Registration Source, long Mode,
        (string Name, Registration Registration)[] Ancestors);
    private static ConditionalWeakTable<Registration, Dictionary<long, PackageFlowReceipt>>? PackageFlowSites;

    private static bool PackageFlowRegistration(Registration r, bool package, long kind) =>
        !r.NativeRegistration && r.InstanceCode is null && r.FileBackedByGlobal && r.MetadataEnabled
        && r.ResourceLocation is { Kind: 1 or 2 } loc && loc.Kind == kind && loc.IsPackage == package;

    // 只在真实同次实际 Register 后生成；任何同名重登记都没有这份独立站点收据。
    /// <summary>冻结普通包接收方的实际直属源码站点，不授予普通具名导入权限。</summary>
    public static void SealPackageFlowSite(string owner, PyModuleInit ownerInit, long site,
        string source, PyModuleInit sourceInit, long mode)
    {
        if (PyProvider.Current is not null || site < 0 || mode is < 1 or > 3
            || !source.StartsWith(owner + ".", StringComparison.Ordinal)
            || source.Length == owner.Length + 1 || source[(owner.Length + 1)..].Contains('.')
            || !Registry.TryGetValue(owner, out var r) || r.Init != ownerInit || r.Package != owner
            || !Registry.TryGetValue(source, out var leaf) || leaf.Init != sourceInit || leaf.Package != owner
            || Cache.ContainsKey(owner) || Cache.ContainsKey(source)
            || r.ResourceLocation is not { Kind: 1 or 2 } loc
            || !PackageFlowRegistration(r, true, loc.Kind)
            || !PackageFlowRegistration(leaf, false, loc.Kind))
            return;
        var ancestors = new List<(string, Registration)>();
        string prefix = owner;
        for (int dot = prefix.LastIndexOf('.'); dot > 0; dot = prefix.LastIndexOf('.'))
        {
            prefix = prefix[..dot];
            if (!Registry.TryGetValue(prefix, out var parent) || parent.Package != prefix
                || Cache.ContainsKey(prefix) || !PackageFlowRegistration(parent, true, loc.Kind))
                return;
            ancestors.Add((prefix, parent));
        }
        var sites = (PackageFlowSites ??= new()).GetValue(r, static _ => new());
        if (!sites.TryAdd(site, new PackageFlowReceipt(source, leaf, mode, ancestors.ToArray())))
            throw new PyRuntimeError("duplicate package flow receiver site");
    }

    private static bool LivePackageFlowRegistration(string name, Registration r, bool package, long kind) =>
        Registry.TryGetValue(name, out var current) && ReferenceEquals(current, r)
        && PackageFlowRegistration(r, package, kind)
        && (kind == 1 || DefaultSourceAuthority.Contains(r));

    private static bool LivePackageFlowLineage(PackageFlowReceipt site, long kind)
    {
        foreach (var (name, reg) in site.Ancestors)
            if (!LivePackageFlowRegistration(name, reg, true, kind)
                || !Cache.TryGetValue(name, out var ancestor) || ancestor.State is not (1 or 2)
                || !SameSource(ancestor, reg) || !MatchesFlowSource(ancestor, name))
                return false;
        return true;
    }

    private static bool LivePackageFlowOwner(string owner, Registration reg, PyModule target, long kind) =>
        PyProvider.Current is null && LivePackageFlowRegistration(owner, reg, true, kind)
        && Cache.TryGetValue(owner, out var current) && ReferenceEquals(current, target)
        && target.State == 1 && !target.ReturnedDuringInitialization
        && SameSource(target, reg) && MatchesFlowSource(target, owner);

    /// <summary>真实包冲突站点用活调用者元数据解析同一已签发直属叶子，按旧流合同发布。</summary>
    public static void ImportPackageFlowStar(string owner, long site, string raw, long level,
        object[] names, PyModuleGet get)
    {
        if (level != 1 || raw.Length == 0 || raw.Contains('.')
            || !Registry.TryGetValue(owner, out var reg) || reg.Get != get
            || PackageFlowSites is null || !PackageFlowSites.TryGetValue(reg, out var sites)
            || !sites.TryGetValue(site, out var proof) || proof.SourceName != owner + "." + raw
            || reg.ResourceLocation is not { Kind: 1 or 2 } loc
            || !Cache.TryGetValue(owner, out var target)
            || !LivePackageFlowOwner(owner, reg, target, loc.Kind)
            || !LivePackageFlowLineage(proof, loc.Kind))
            throw UnsupportedStar("unverified package flow receiver site");

        // 只解析一次活 metadata；真实类型/警告/错误在任何子执行前发生。
        string name = ResolvedHardName(get, raw, level);
        if (name != proof.SourceName || !LivePackageFlowOwner(owner, reg, target, loc.Kind)
            || !LivePackageFlowRegistration(name, proof.Source, false, loc.Kind)
            || ReadStar(target, "__getattr__", out _)
            || target.Metadata?.ResourceUnchanged(target) != true)
            throw UnsupportedStar("package flow receiver context changed");

        // 热源不重查父路径或重挂孤儿；冷源复用实际导入生命周期，不重建初始化器。
        if (!Cache.TryGetValue(name, out var source))
        {
            RequireSourceImportPath(name, target, raw, proof.Source);
            if (!LivePackageFlowOwner(owner, reg, target, loc.Kind)
                || !LivePackageFlowLineage(proof, loc.Kind)
                || !LivePackageFlowRegistration(name, proof.Source, false, loc.Kind))
                throw UnsupportedStar("package flow source changed during path check");
            if (!Cache.TryGetValue(name, out source))
                source = InitializeRegisteredModule(name, target, raw, proof.Source);
        }

        if (!LivePackageFlowOwner(owner, reg, target, loc.Kind)
            || !LivePackageFlowLineage(proof, loc.Kind)
            || !LivePackageFlowRegistration(name, proof.Source, false, loc.Kind)
            || !SameSource(source, proof.Source) || !LegacySource(source, name)
            || source.State != 2 || ReferenceEquals(source, target) || ReadStar(source, "__getattr__", out _)
            || ReadStar(target, "__getattr__", out _) || target.Metadata?.ResourceUnchanged(target) != true)
            throw UnsupportedStar("package flow source or receiver changed");
        PublishLegacyFlow(source, target, name, owner, false, names, proof.Mode == 2, proof.Mode == 3);
    }
}

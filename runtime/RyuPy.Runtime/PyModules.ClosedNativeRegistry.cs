// 仅新显式多组启动冷路。真实Registry已登记对象须保持身份，新增名字及Cache来源须精确核验。
// 注意：此快照只证明初始注册，不证明Python运行期属性或权限不可变。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyModules
{
    private static Dictionary<string, Registration>? groupedRegistrySnapshot;
    private static Dictionary<string, PyModule>? groupedCacheSnapshot;

    private static void RequireGroupedNativeAuthority()
    {
        if (PyProvider.Current is not null || CandidateCode.Count != 0 || ActiveUnavailable.Count != 0
            || CandidateRoots.Count != 0 || CandidateLocations.Count != 0 || CandidateDependencies.Count != 0
            || CandidateErrors.Count != 0 || candidatePlan is not null || CacheAliasNames is not null)
            throw new PyRuntimeError("closed native registry authority changed");
        foreach (var pair in Cache)
        {
            if (!Registry.TryGetValue(pair.Key, out var registration) || !registration.NativeRegistration
                || !pair.Value.IsNativeRegistration || pair.Value.ForeignObject is not null || pair.Value.State != 2)
                throw new PyRuntimeError("closed native cache has an uncertified binding");
        }
    }

    internal static void BeginClosedNativeRegistrySnapshot()
    {
        RequireGroupedNativeAuthority();
        if (groupedRegistrySnapshot is not null || groupedCacheSnapshot is not null || Registry.Count != 2
            || !Registry.TryGetValue("sys", out var system) || !system.NativeRegistration
            || !Registry.TryGetValue("builtins", out var builtins) || !builtins.NativeRegistration)
            throw new PyRuntimeError("closed native core registry does not match");
        groupedRegistrySnapshot = new(Registry, StringComparer.Ordinal);
        groupedCacheSnapshot = new(Cache, StringComparer.Ordinal);
    }

    private static void RequireGroupedNativePrevious(bool exact)
    {
        RequireGroupedNativeAuthority();
        if (groupedRegistrySnapshot is not { } registry || groupedCacheSnapshot is not { } cache
            || exact && (Registry.Count != registry.Count || Cache.Count != cache.Count))
            throw new PyRuntimeError("closed native registry snapshot does not match");
        foreach (var pair in registry)
            if (!Registry.TryGetValue(pair.Key, out var current) || !ReferenceEquals(current, pair.Value))
                throw new PyRuntimeError("closed native registrar changed a previous registration");
        foreach (var pair in cache)
            if (!Cache.TryGetValue(pair.Key, out var current) || !ReferenceEquals(current, pair.Value))
                throw new PyRuntimeError("closed native registrar changed a previous cached module");
    }

    internal static void RequireClosedNativeRegistryUnchanged(string[] names)
    {
        RequireGroupedNativePrevious(exact: true);
        foreach (var name in names)
            if (Registry.ContainsKey(name)) throw new PyRuntimeError("closed native registrar name is already registered");
    }

    internal static void CommitClosedNativeRegistryGroup(string[] names)
    {
        RequireGroupedNativePrevious(exact: false);
        var registry = groupedRegistrySnapshot!;
        var cache = groupedCacheSnapshot!;
        if (Registry.Count != registry.Count + names.Length)
            throw new PyRuntimeError("closed native registrar added unexpected names");
        // Check all before committing a new ledger. Real original helper
        // may eagerly initialize its required native parent/child.
        var unique = new HashSet<string>(StringComparer.Ordinal);
        foreach (var name in names)
            if (!unique.Add(name) || registry.ContainsKey(name)
                || !Registry.TryGetValue(name, out var registration) || !registration.NativeRegistration)
                throw new PyRuntimeError("closed native registrar did not publish its exact names");
        foreach (var name in names) registry.Add(name, Registry[name]);
        foreach (var pair in Cache) cache.TryAdd(pair.Key, pair.Value);
    }

    internal static void FinishClosedNativeRegistrySnapshot()
    {
        RequireGroupedNativePrevious(exact: true);
        groupedRegistrySnapshot = null;
        groupedCacheSnapshot = null;
    }
}

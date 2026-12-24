// 跨模块闭图的所有权只来自当前初始化的真实模块和编译器提供的源令牌。
// 失败的模块会被原有导入生命周期移出缓存；旧别名和旧执行令牌不能签发新权限。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

public static partial class PyModules
{
    private sealed record LinkedMember(PyClass Value, object?[] Bases, string Plan);

    private sealed class LinkedExecution(ModuleExecutionSource owner, Registration registration)
    {
        internal readonly ModuleExecutionSource Owner = owner;
        internal readonly Registration Registration = registration;
        internal readonly int InitializingThread = Environment.CurrentManagedThreadId;
        internal readonly Dictionary<string, LinkedMember> Classes = new(StringComparer.Ordinal);
        // 只为已签发的普通顶层 def 分配，和类的所有权表没有替代理解。
        internal Dictionary<string, PyFunction>? Functions;
        internal Dictionary<string, (string Binding, PyClass Helper)>? SetterHelpers;
    }

    private static class LinkedRegistry
    {
        internal static readonly ConditionalWeakTable<PyModule, LinkedExecution> Active = new();
    }

    private static PyNotImplementedError InvalidLinked() =>
        new("linked diamond requires exact committed classes from current compiled module executions");

    private static LinkedExecution CurrentLinked(string name, ModuleExecutionSource? owner,
        string? earlyRoot = null, object? captured = null)
    {
        if (PyProvider.Current is not null || !Cache.TryGetValue(name, out var module)
            || module.Name != name || module.IsNativeRegistration || module.ForeignObject is not null
            || !Registry.TryGetValue(name, out var registration)
            || registration.InstanceCode is not null || registration.NativeRegistration
            || (owner is null ? module.State != 2 && !(earlyRoot is not null && module.State == 1)
                              : module.State != 1)) throw InvalidLinked();
        if (owner is not null)
        {
            if (owner.Source is not { IsInstance: false } source || source.InitialName != name
                || owner.Module is not string current || current != name
                || source.LegacyGetter != registration.Get) throw InvalidLinked();
            if (!LinkedRegistry.Active.TryGetValue(module, out var active))
                LinkedRegistry.Active.Add(module, new LinkedExecution(owner, registration));
            else if (!ReferenceEquals(active.Owner, owner)) throw InvalidLinked();
        }
        if (!LinkedRegistry.Active.TryGetValue(module, out var result)
            || !ReferenceEquals(result.Registration, registration)) throw InvalidLinked();
        if (owner is null && module.State == 1)
        {
            // 类冷提交早于 Python 名字发布。仅限当前线程栈上的这次初始化，且公开根绑定
            // 已能读到同一已终结对象；不是给所有进行中模块、父臂或旧执行开通道。
            if (earlyRoot is null || result.InitializingThread != Environment.CurrentManagedThreadId
                || !PyTraceback.ContainsActiveModuleExecution(result.Owner)
                || !result.Classes.TryGetValue(earlyRoot, out var root)
                || root.Bases.Length != 0 || !root.Plan.StartsWith("@live:", StringComparison.Ordinal)
                || !ReferenceEquals(root.Value, captured)
                || !PublishedRootMatches(registration, earlyRoot, root.Value)) throw InvalidLinked();
        }
        return result;
    }

    private static bool PublishedRootMatches(Registration registration, string name, PyClass expected)
    {
        try { return ReferenceEquals(registration.Get(name), expected); }
        catch (PyBaseException error) when (error is PyNameError or PyAttributeError) { return false; }
    }

    internal static PyClass PrepareLinked(string name, object?[] bases, string plan)
    {
        if (PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw InvalidLinked();
        _ = ValidateLinked(owner, name, bases, plan);
        PyClass cls;
        if (bases.Length >= 2 || bases is [PyClass { HasMultipleInheritance: true }])
        {
            cls = new PyClass(name);
            cls.PrepareMultipleBases(bases);
            PyClassNamespaceMetadata.Capture(cls);
        }
        else cls = (PyClass)PyOps.MakeClass(name, bases, null);
        cls.StageNativeBase(owner, name, bases, linked: plan);
        return cls;
    }

    private static PyClass RequireParent(string key, string destination, object? value, bool rootOnly, bool live)
    {
        string[] parts = key.Split('#');
        if (parts.Length != 2 || parts[0] == destination) throw InvalidLinked();
        var imported = CurrentLinked(parts[0], null, live && rootOnly ? parts[1] : null, value);
        // from 导入和派生边保存对象，不是对原模块公开名称的活引用。
        // CurrentLinked 已核当前模块、注册与执行；再核该次发布的确切对象。
        // 公共槽随后重绑不会使旧对象失效，但新同名对象和失败执行的旧类均不匹配。
        if (!imported.Classes.TryGetValue(parts[1], out var item)
            || !ReferenceEquals(item.Value, value)
            || !item.Value.IsCompletedOrdinaryLexicalBase || item.Value.HasForeignHierarchy
            || item.Value.HasMultipleInheritance || PyAbc.IsAbc(item.Value)) throw InvalidLinked();
        if (rootOnly)
        {
            if (item.Bases.Length != 0 || item.Value.BaseClass is not null) throw InvalidLinked();
        }
        else
        {
            // 叶类再次核对两条祖先边；即使根模块在两次 import 之间失败重试，也不能沿用旧权限。
            var keys = PlanKeys(item.Plan, out bool liveArm);
            if (keys.Length != 2 || item.Bases is not [var root]
                || !ReferenceEquals(RequireParent(keys[1], parts[0], root, true, live && liveArm), item.Value.BaseClass))
                throw InvalidLinked();
        }
        PyLexicalClassFactory.ValidateFamily(item.Value);
        item.Value.ValidateMiStructuralMetadata();
        return item.Value;
    }

    private static string[] PlanKeys(string plan, out bool live)
    {
        live = plan.StartsWith("@live:", StringComparison.Ordinal);
        return (live ? plan[6..] : plan).Split(',');
    }

    private static LinkedExecution ValidateLinked(ModuleExecutionSource owner, string name, object?[] bases, string plan)
    {
        string[] keys = PlanKeys(plan, out bool live);
        if (bases.Length > (live ? 8 : 2) || keys.Length != bases.Length + 1 || owner.Source is not { } source
            || keys[0] != source.InitialName + "#" + name) throw InvalidLinked();
        var current = CurrentLinked(source.InitialName, owner);
        if (current.Classes.ContainsKey(name)) throw InvalidLinked();
        if (live)
        {
            ValidateLinkedDag(current, keys, bases);
            return current;
        }
        for (int i = 0; i < bases.Length; i++)
            RequireParent(keys[i + 1], source.InitialName, bases[i], bases.Length == 1, live);
        if (bases is [PyClass left, PyClass right] && (ReferenceEquals(left, right)
            || left.BaseClass is not { BaseClass: null } root || !ReferenceEquals(root, right.BaseClass)))
            throw InvalidLinked();
        return current;
    }

    internal static void PublishLinked(ModuleExecutionSource owner, string name, object?[] bases,
        string plan, PyClass cls)
    {
        var current = ValidateLinked(owner, name, bases, plan);
        if (plan.StartsWith("@live:", StringComparison.Ordinal)) RequirePlainDagLayout(cls);
        PyLexicalClassFactory.ValidateFamily(cls);
        cls.ValidateMiStructuralMetadata();
        if (!current.Classes.TryAdd(name, new LinkedMember(cls, bases, plan))) throw InvalidLinked();
        // 已成功真实签发后的无抛出冷状态位，仅保护通过纯字典权威验证的链接类。
        if (plan.StartsWith("@live:", StringComparison.Ordinal) && cls.HasReflectedDictionaryOnlyLayout)
            cls.ProtectLinkedReflectedDictionaryLayout();
        if (plan.StartsWith("@live:", StringComparison.Ordinal) && cls.HasCachedDictionaryOnlyLayout)
            cls.ProtectLinkedCachedDictionaryLayout();
        if (plan.StartsWith("@live:", StringComparison.Ordinal) && cls.HasLinkedMixedDictionaryLayout)
            cls.ProtectLinkedMixedDictionaryLayout();
    }
}

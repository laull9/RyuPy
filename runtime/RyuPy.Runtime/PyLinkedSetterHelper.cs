// 仅实际当前源模块的先行普通 helper 及已选 @live 类体可消费这张独立收据。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>实际同源普通根类终结并公开之后签发独立 helper 凭据。</summary>
    public static void PublishLinkedSetterHelper(object? value, string binding, string token)
    {
        if (value is not PyClass helper || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw PyModules.InvalidSetterHelper();
        PyModules.PublishSetterHelper(owner, helper, binding, token);
    }

    /// <summary>当前受证类体只对真实前序 helper 调用一次并保留原对象。</summary>
    public static object ConstructLinkedSetterValue(object? value, string binding, string token)
    {
        if (value is not PyClass target || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw PyModules.InvalidSetterHelper();
        return PyModules.ConstructSetterHelper(owner, target, binding, token);
    }
}

public static partial class PyModules
{
    internal static PyNotImplementedError InvalidSetterHelper() =>
        new("linked setter helper requires its exact current ordinary source definition and constructor");

    internal static void PublishSetterHelper(ModuleExecutionSource owner, PyClass helper, string binding, string token)
    {
        if (owner.Source is not { IsInstance: false } source || token.Length == 0 || binding.Length == 0
            || binding.StartsWith("__", StringComparison.Ordinal) || helper.Name != binding)
            throw InvalidSetterHelper();
        var current = CurrentLinked(source.InitialName, owner);
        var module = Cache[source.InitialName];
        if (module.DynamicAttributes.ContainsKey(binding) || current.Classes.ContainsKey(binding)
            || !PublishedRootMatches(current.Registration, binding, helper) || !helper.IsOrdinarySetterHelper())
            throw InvalidSetterHelper();
        current.SetterHelpers ??= new(StringComparer.Ordinal);
        if (!current.SetterHelpers.TryAdd(token, (binding, helper))) throw InvalidSetterHelper();
    }

    internal static object ConstructSetterHelper(ModuleExecutionSource owner, PyClass target, string binding, string token)
    {
        if (owner.Source is not { IsInstance: false } source || !target.OwnsPendingDescriptor(owner)
            || target.Attributes.ContainsKey(binding))
            throw InvalidSetterHelper();
        var current = CurrentLinked(source.InitialName, owner);
        if (current.SetterHelpers is not { } helpers || !helpers.TryGetValue(token, out var issued)
            || issued.Binding != binding || Cache[source.InitialName].DynamicAttributes.ContainsKey(binding))
            throw InvalidSetterHelper();
        // 此真实名字只读一次：实际对象/当前模块公开槽必须仍是签发的那个 helper。
        object? value = ReadLinkedSourceName(target, owner, binding);
        if (!ReferenceEquals(value, issued.Helper) || !issued.Helper.IsOrdinarySetterHelper())
            throw InvalidSetterHelper();
        object? result = issued.Helper.Invoke([], [], []);
        if (result is not PyInstance instance || instance.GetType() != typeof(PyInstance)
            || !ReferenceEquals(instance.Class, issued.Helper) || instance.ForeignInstance is not null)
            throw InvalidSetterHelper();
        target.RecordLinkedSetter(instance, issued.Helper);
        return instance;
    }
}

public sealed partial class PyClass
{
    // 无显式基、无额外描述符、无构造钩子；不凭公共 __module__ 或任意名字判定布局。
    internal bool IsOrdinarySetterHelper()
    {
        if (!IsCompletedOrdinaryLexicalBase || HasForeignHierarchy || BaseClass is not null
            || HasMultipleInheritance || HasSlotLayout || IsSealedLocalDataclass || PyAbc.IsAbc(this)
            || _publication is not null || Template is not null || IsNativeRuntimeClass
            || MaterializeTypeDictionary || MaterializeReflectedDictionary)
            return false;
        if (!Attributes.TryGetValue("__set__", out var value) || value is not PyFunction) return false;
        foreach (var pair in Attributes)
            if (pair.Key is not ("__set__" or "__doc__" or "__module__" or "__qualname__")
                && (pair.Key.StartsWith("__", StringComparison.Ordinal) || pair.Value is IPyNativeDescriptor
                    || PySetterDescriptor.Supports(pair.Value)))
                return false;
        var actual = Construction();
        return !actual.Special && !actual.CustomNew && !actual.CustomInit;
    }

    private Dictionary<PyInstance, PyClass>? _pendingLinkedSetters;

    internal void RecordLinkedSetter(PyInstance instance, PyClass helper)
    {
        _pendingLinkedSetters ??= new(ReferenceEqualityComparer.Instance);
        if (!_pendingLinkedSetters.TryAdd(instance, helper)) throw PyModules.InvalidSetterHelper();
    }
}

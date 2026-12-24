// 独立冻结的 ordinary linked mixed setter/cache 布局。旧反射、缓存-only权限不变。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool HasLinkedMixedDictionaryLayout { get; private set; }
    private bool _linkedMixedDictionaryProtected;
    private Dictionary<string, PyCachedProperty>? _mixedCachedProperties;
    private Dictionary<string, PyInstance>? _mixedSetters;

    private bool OwnsMixedCachedProperty(string name, object? raw) =>
        raw is PyCachedProperty cache && cache.IsNamedOrdinaryMethod(name)
        && _mixedCachedProperties is { } values && values.TryGetValue(name, out var original)
        && ReferenceEquals(raw, original);

    private bool OwnsMixedSetter(string name, object? raw) =>
        raw is PyInstance descriptor && descriptor.GetType() == typeof(PyInstance)
        && descriptor.Class.IsOrdinarySetterHelper() && PySetterDescriptor.Supports(raw)
        && _mixedSetters is { } values && values.TryGetValue(name, out var original)
        && ReferenceEquals(raw, original);

    private void FreezeLinkedMixedDictionaryLayout(List<PyClass> parents, bool ownSlots, bool cached, bool setter)
    {
        if (_publication?.Linked is not { } plan || !plan.StartsWith("@live:", StringComparison.Ordinal)
            || ownSlots || !HasSlotLayout || !(cached && setter && _pendingLinkedSetters is not null
                || parents.Exists(static parent => parent._linkedMixedDictionaryProtected)))
            return;
        Dictionary<string, PyCachedProperty>? caches = null;
        Dictionary<string, PyInstance>? setters = null;
        var seen = new HashSet<PyInstance>(ReferenceEqualityComparer.Instance);
        foreach (var pair in Attributes)
        {
            if (pair.Value is PyCachedProperty property)
            {
                if (!property.IsNamedOrdinaryMethod(pair.Key)) return;
                (caches ??= new(StringComparer.Ordinal)).Add(pair.Key, property);
            }
            else if (PySetterDescriptor.Supports(pair.Value))
            {
                if (pair.Value is not PyInstance value || _pendingLinkedSetters is not { } pending
                    || !pending.TryGetValue(value, out var helper) || !ReferenceEquals(value.Class, helper)
                    || !helper.IsOrdinarySetterHelper()) return;
                (setters ??= new(StringComparer.Ordinal)).Add(pair.Key, value);
                seen.Add(value);
            }
        }
        if (cached != (caches is not null) || setter != (setters is not null)
            || seen.Count != (_pendingLinkedSetters?.Count ?? 0)) return;
        _mixedCachedProperties = caches;
        _mixedSetters = setters;
        if (!MixedDictionaryFieldsCurrent()) return;
        _pendingLinkedSetters = null;
        HasLinkedMixedDictionaryLayout = true;
    }

    private bool MixedDictionaryFieldsCurrent()
    {
        if (!HasOrdinaryLexicalLayout || HasForeignHierarchy || HasDictC3Layout || IsSealedLocalDataclass
            || PyAbc.IsAbc(this) || !HasInstanceDictionary || Template is not null || MaterializeTypeDictionary
            || MaterializeReflectedDictionary || HasReflectedDictionaryOnlyLayout || HasCachedDictionaryOnlyLayout
            || _nativeSlots is not null || _nativeSlotDescriptors.Count != 0 || _fixedSlotOwners.Count != 0)
            return false;
        foreach (var pair in Attributes)
        {
            if (BreaksReflectedDictionaryProtocol(pair.Key)) return false;
            if (pair.Value is PyCachedProperty)
            {
                if (!OwnsMixedCachedProperty(pair.Key, pair.Value)) return false;
                continue;
            }
            // 已签发 setter 的协议污染不能因 Supports 变 false 而降级为普通值。
            if (_mixedSetters is { } setters && setters.TryGetValue(pair.Key, out var original)
                && ReferenceEquals(pair.Value, original))
            {
                if (!OwnsMixedSetter(pair.Key, pair.Value)) return false;
                continue;
            }
            if (pair.Value is IPyNativeDescriptor || PySetterDescriptor.Supports(pair.Value) || pair.Value is PyInstance)
                return false;
        }
        return true;
    }

    internal bool VerifyLinkedMixedDictionaryLayout()
    {
        if (!HasLinkedMixedDictionaryLayout) return false;
        var proven = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        var active = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        if (!Visit(this)) return false;

        var linear = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        foreach (PyClass item in MroClasses())
            if (!proven.Contains(item) || !linear.Add(item)) return false;
        return linear.SetEquals(proven);

        bool Visit(PyClass current)
        {
            if (proven.Contains(current)) return true;
            if (proven.Count + active.Count >= 128 || !active.Add(current)
                || !current.IsCompletedOrdinaryLexicalBase || !current._slotLayoutReady
                || current.HasSlotLayout != current.HasLinkedMixedDictionaryLayout
                || current.HasLinkedMixedDictionaryLayout && !ReferenceEquals(current, this)
                    && !current._linkedMixedDictionaryProtected || !current.MixedDictionaryFieldsCurrent())
                return false;
            if (current._miBasesTuple is { } bases)
            {
                if (bases.Items.Length == 0 || !ReferenceEquals(current.BaseClass, bases.Items[0] as PyClass)) return false;
                foreach (object? actual in bases.Items)
                {
                    if (ReferenceEquals(actual, PyBaseObject.Type)) continue;
                    if (actual is not PyClass parent || !Visit(parent)) return false;
                }
            }
            else if (current.BaseClass is { } parent && !Visit(parent)) return false;
            active.Remove(current);
            proven.Add(current);
            return true;
        }
    }

    internal void ProtectLinkedMixedDictionaryLayout()
    {
        if (!HasLinkedMixedDictionaryLayout || !IsCompletedOrdinaryLexicalBase) return;
        _linkedMixedDictionaryProtected = true;
        IsLexicalFactoryFamily = true;
        _lexicalValidatedVersion = -1;
    }
}

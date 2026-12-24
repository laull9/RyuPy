// 普通链接类的缓存属性仅消费已经冻结的纯实例字典事实，不借反射字典/固定槽的权限。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool HasCachedDictionaryOnlyLayout { get; private set; }
    private bool _linkedCachedDictionaryProtected;
    private Dictionary<string, PyCachedProperty>? _frozenCachedProperties;

    private bool OwnsFrozenCachedProperty(string name, object? value) =>
        value is PyCachedProperty cached && cached.IsNamedOrdinaryMethod(name)
        && _frozenCachedProperties is { } frozen && frozen.TryGetValue(name, out var original)
        && ReferenceEquals(cached, original);

    // 标记只由本次真实链接定义在原终结点签发。公开类属性不提供布局/来源凭据。
    private void FreezeLinkedCachedDictionaryOnlyLayout(List<PyClass> parents, bool ownSlots, bool cached, bool setter)
    {
        if (_publication?.Linked is not { } plan || !plan.StartsWith("@live:", StringComparison.Ordinal)
            || ownSlots || setter || !HasSlotLayout)
            return;
        if (!cached && !parents.Exists(static parent => parent._linkedCachedDictionaryProtected))
            return;
        Dictionary<string, PyCachedProperty>? own = null;
        foreach (var pair in Attributes)
        {
            if (pair.Value is not PyCachedProperty descriptor) continue;
            if (!descriptor.IsNamedOrdinaryMethod(pair.Key)) return;
            (own ??= new(StringComparer.Ordinal)).Add(pair.Key, descriptor);
        }
        if (cached != (own is not null)) return;
        if (!CachedDictionaryFieldsCurrent(own)) return;
        _frozenCachedProperties = own;
        HasCachedDictionaryOnlyLayout = true;
    }

    // 这里只读内部字段。既有普通描述符能力仍需由原 ValidateFamily 独立证明。
    private bool CachedDictionaryFieldsCurrent(Dictionary<string, PyCachedProperty>? frozen)
    {
        if (!HasOrdinaryLexicalLayout || HasForeignHierarchy || HasDictC3Layout || IsSealedLocalDataclass
            || PyAbc.IsAbc(this) || !HasInstanceDictionary || Template is not null || MaterializeTypeDictionary
            || MaterializeReflectedDictionary || HasReflectedDictionaryOnlyLayout
            || _nativeSlots is not null || _nativeSlotDescriptors.Count != 0 || _fixedSlotOwners.Count != 0)
            return false;
        foreach (var pair in Attributes)
        {
            if (BreaksReflectedDictionaryProtocol(pair.Key)) return false;
            if (pair.Value is PyCachedProperty descriptor)
            {
                if (frozen is null || !frozen.TryGetValue(pair.Key, out var original)
                    || !ReferenceEquals(original, descriptor) || !descriptor.IsNamedOrdinaryMethod(pair.Key))
                    return false;
                continue;
            }
            if (pair.Value is IPyNativeDescriptor || PySetterDescriptor.Supports(pair.Value)) return false;
        }
        return true;
    }

    // 真实有序基边及线性序列仍由现有 C3 实现负责，额外只证每个祖先的实际存储/协议。
    internal bool VerifyCachedDictionaryOnlyLayout()
    {
        if (!HasCachedDictionaryOnlyLayout) return false;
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
                || current.HasSlotLayout != current.HasCachedDictionaryOnlyLayout
                || current.HasCachedDictionaryOnlyLayout && !ReferenceEquals(current, this)
                    && !current._linkedCachedDictionaryProtected
                || !current.CachedDictionaryFieldsCurrent(current._frozenCachedProperties)) return false;
            if (current._miBasesTuple is { } bases)
            {
                if (bases.Items.Length == 0 || !ReferenceEquals(current.BaseClass, bases.Items[0] as PyClass))
                    return false;
                foreach (object? actual in bases.Items)
                {
                    if (ReferenceEquals(actual, PyBaseObject.Type)) continue;
                    if (actual is not PyClass parent || !Visit(parent)) return false;
                }
            }
            else if (current.BaseClass is { } parent && !Visit(parent))
                return false;

            active.Remove(current);
            proven.Add(current);
            return true;
        }
    }

    internal void RequireLinkedCachedDictionaryReady()
    {
        if (_linkedCachedDictionaryProtected || _linkedMixedDictionaryProtected) RequireLexicalFactoryReady();
    }

    // 原真实链接 TryAdd 成功后才调用。无用户回调、无抛出；仅新签发类启用原版本失效冷路。
    internal void ProtectLinkedCachedDictionaryLayout()
    {
        if (!HasCachedDictionaryOnlyLayout || !IsCompletedOrdinaryLexicalBase) return;
        _linkedCachedDictionaryProtected = true;
        IsLexicalFactoryFamily = true;
        _lexicalValidatedVersion = -1;
    }
}

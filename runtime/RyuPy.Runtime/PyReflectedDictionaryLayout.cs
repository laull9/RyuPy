// 真实反射字典与固定槽是不同的冷布局事实。只认证已经终结的实际类、直接父边与当前内部字段；
// 实例仍使用原 SlotDictionary，普通数组/PIC 热路径不读取本标记。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool HasReflectedDictionaryOnlyLayout { get; private set; }
    private bool _linkedReflectedDictionaryProtected;

    // __getattr__ 是现有普通读取兜底，不改变字典身份。原 own-request 反射守卫保持更窄的旧合同。
    private static bool BreaksReflectedDictionaryProtocol(string name) => name is
        "__slots__" or "__dict__" or "__class__" or "__classcell__" or "__getattribute__"
        or "__setattr__" or "__delattr__" or "__new__" or "__init_subclass__" or "__weakref__"
        or "__bases__" or "__base__" or "__mro__";

    // 终结时的实际状态与之后的消费点共用检查。不会读取公开 __bases__/__mro__ 或执行用户描述符。
    private bool ReflectedDictionaryFieldsCurrent()
    {
        if (!HasOrdinaryLexicalLayout || HasForeignHierarchy || HasDictC3Layout || IsSealedLocalDataclass
            || PyAbc.IsAbc(this) || !HasInstanceDictionary || Template is not null || MaterializeTypeDictionary
            || _nativeSlots is not null || _nativeSlotDescriptors.Count != 0 || _fixedSlotOwners.Count != 0)
            return false;
        foreach (var pair in Attributes)
            if (BreaksReflectedDictionaryProtocol(pair.Key) || pair.Value is IPyNativeDescriptor
                || PySetterDescriptor.Supports(pair.Value))
                return false;
        return true;
    }

    private void FreezeReflectedDictionaryOnlyLayout(List<PyClass> parents, bool ownSlots, bool cached, bool setter)
    {
        // 只有实际反射请求或真实继承该事实的类进行附加冷验证；未选择的普通类仍保持原布局。
        if (!MaterializeReflectedDictionary && !parents.Exists(static parent => parent.HasReflectedDictionaryOnlyLayout))
            return;
        if (ownSlots || cached || setter || !HasSlotLayout || !ReflectedDictionaryFieldsCurrent())
            return;
        foreach (PyClass parent in parents)
            if (!parent.VerifyReflectedDictionaryTree())
                return;
        HasReflectedDictionaryOnlyLayout = true;
    }

    /// <summary>真实反射字典事实的冷消费；仍需调用者独立验证类图、已发布实例/执行与实际父边。</summary>
    internal bool VerifyReflectedDictionaryOnlyLayout() =>
        HasReflectedDictionaryOnlyLayout && VerifyReflectedDictionaryTree();

    private bool VerifyReflectedDictionaryTree()
    {
        var proven = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        var active = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        if (!Visit(this)) return false;
        // 内部线性化必须恰好覆盖由真实直接父边到达的类，不能靠公开元数据或残留短名补位。
        var linear = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        foreach (PyClass item in MroClasses())
            if (!proven.Contains(item) || !linear.Add(item)) return false;
        return linear.SetEquals(proven);

        bool Visit(PyClass current)
        {
            if (proven.Contains(current)) return true;
            if (proven.Count + active.Count >= 128 || !active.Add(current)
                || !current.IsCompletedOrdinaryLexicalBase || !current._slotLayoutReady
                || current.HasSlotLayout != current.HasReflectedDictionaryOnlyLayout
                || !current.ReflectedDictionaryFieldsCurrent()) return false;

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

    // 调用者在真正已提交的原生类图中完成验证后才能使用。单纯设置拒绝破坏布局的变更，
    // 不签发类身份，不调用用户代码；非 linked/JIT 类不受该附加协议保护。
    internal void ProtectLinkedReflectedDictionaryLayout()
    {
        if (HasReflectedDictionaryOnlyLayout && IsCompletedOrdinaryLexicalBase)
            _linkedReflectedDictionaryProtected = true;
    }
}

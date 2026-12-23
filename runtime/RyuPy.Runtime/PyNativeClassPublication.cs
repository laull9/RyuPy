// 原生类派生权限的冷提交。类体异常时尚未写模块表；普通类终结和 C3 成功后才公开基值身份。
// 不是 Python 名字发布点：类 cell、装饰器与最终全局绑定仍由编译器按原顺序处理。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    // 只在已选原生合同的类定义期间持有；没有额外的实例字段或方法调用热路径。
    private sealed record Publication(ModuleExecutionSource Owner, string? BindingKey, object?[] Bases, bool View, string? Linked, bool DeclaredSlots);
    private Publication? _publication;

    internal void StageNativeBase(ModuleExecutionSource owner, string? bindingKey, object?[] bases, bool view = false, string? linked = null, bool declaredSlots = false)
    {
        if (_publication is not null) throw InvalidPublication();
        // 只冻结引用；不得重求值基表达式，或让调用者后续修改 params 数组改变原始顺序。
        _publication = new(owner, bindingKey, (object?[])bases.Clone(), view, linked, declaredSlots);
        if (IsCompletedOrdinaryLexicalBase) CommitNativeBase();
    }

    internal void CommitNativeBase()
    {
        if (_publication is not { } plan) return;
        _publication = null;
        if (!ReferenceEquals(PyTraceback.CallerSource(1).Origin, plan.Owner)
            || !IsCompletedOrdinaryLexicalBase || HasForeignHierarchy || PyAbc.IsAbc(this))
            throw InvalidPublication();

        // 只读已终结的内部布局，不经可改写的 __bases__ 或任何用户描述符。
        var actual = DirectBasesTuple().Items;
        if (plan.Bases.Length == 0)
        {
            if (actual is not [var root] || !ReferenceEquals(root, PyBaseObject.Type)) throw InvalidPublication();
        }
        else
        {
            if (actual.Length != plan.Bases.Length) throw InvalidPublication();
            for (int i = 0; i < actual.Length; i++)
                if (!ReferenceEquals(actual[i], plan.Bases[i])) throw InvalidPublication();
        }

        if (plan.DeclaredSlots)
        {
            if (plan.Linked is not null || plan.View || plan.BindingKey is not { } slotKey
                || !HasSlotLayout || HasInstanceDictionary || _nativeSlots is not { Length: > 0 })
                throw InvalidPublication();
            PyLexicalClassFactory.ValidateFamily(this);
            var slots = plan.Owner.NativeSlotBases ??= new(StringComparer.Ordinal);
            if (!slots.TryAdd(slotKey, this)) throw InvalidPublication();
        }
        else if (plan.Linked is { } linked)
        {
            if (plan.View || plan.BindingKey is not { } linkedName) throw InvalidPublication();
            PyModules.PublishLinked(plan.Owner, linkedName, plan.Bases, linked, this);
        }
        else if (plan.View)
        {
            if (plan.BindingKey is not { } viewKey) throw InvalidPublication();
            var views = plan.Owner.NativeViewBases ??= new(StringComparer.Ordinal);
            if (!views.TryAdd(viewKey, this)) throw InvalidPublication();
        }
        else if (plan.BindingKey is { } key)
        {
            var members = plan.Owner.NativeSiblingBases ??= new(StringComparer.Ordinal);
            if (!members.TryAdd(key, this)) throw InvalidPublication();
        }
        else
        {
            // 真实序列 ABC 与同名用户类绝不共用派生权限。
            if (actual is not [PyClass parent] || !PyAbc.IsAbc(parent)
                || parent.Name is not ("Sequence" or "MutableSequence")) throw InvalidPublication();
            (plan.Owner.NativeSequenceBases ??= new(ReferenceEqualityComparer.Instance)).Add(this);
        }
    }

    internal void AbortNativeBase() => _publication = null;

    private static PyNotImplementedError InvalidPublication() =>
        new("native class publication requires the completed class and frozen bases of this module execution");
}

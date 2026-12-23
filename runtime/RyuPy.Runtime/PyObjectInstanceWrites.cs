// 实例字段写入与绑定参数辅助；从对象协议partial拆出，保留原调用和数据描述符优先级。
using System;

namespace RyuPy.Runtime;

public static partial class PyObject
{
    // 仅已完成的普通用户实例参与；不改变外来、模板或专用布局的既有路径。
    internal static bool HasOrdinaryWriteHook(PyInstance instance, out object? setter, out PyClass owner)
    {
        if (instance.GetType() == typeof(PyInstance) && instance.Class.IsCompletedOrdinaryLexicalBase
            && instance.Class.Template is null && !instance.Class.HasForeignHierarchy)
            return instance.Class.TryLookup("__setattr__", out owner, out setter);
        setter = null;
        owner = null!;
        return false;
    }

    /// <summary>写实例属性；无用户写钩子时保持既有描述符优先级。</summary>
    private static void SetInstanceAttr(PyInstance instance, string name, object? value)
    {
        instance.Class.RequireLexicalFactoryReady();
        if (instance.ForeignInstance is { } foreignInstance)
        {
            SetAttr(foreignInstance, name, value);
            return;
        }
        if (instance.Class.GenericDefinition is not null
            && (name is "__dict__" or "__class__" || instance.Class.TryLookup("__setattr__", out _, out _)))
            throw PyTypingGeneric.Unsupported("Generic subclass instance mutation protocol is not supported");
        instance.Class.GuardInheritedGenericProtocol("__setattr__");
        if (instance.Class.IsTypingGenericRoot) PyTypingGenericMetadata.MutateInstance(instance.Class, name, deleting: false);
        PyStringLayout.GuardInstanceMutation(instance, name);
        PyListLayout.GuardInstanceMutation(instance, name);
        PyDictLayout.GuardInstanceMutation(instance, name);
        PyEnum.GuardMemberMutation(instance, name);
        instance.Class.CheckDataclassWrite(name, deleting: false);
        if (instance.Class.HasSlotLayout && instance.Class.Template is not null
            && PyDataclassTemplate.InvokeMutation(instance, "__setattr__", name, value)) return;
        // 普通用户类只查真实类型链，不查实例同名字段。显式 object.__setattr__
        // 仍走下面的基础写路径；包括 property setter，不再次进入用户 hook。
        if (HasOrdinaryWriteHook(instance, out var setter, out var declaring))
        {
            if (!declaring.IsCompletedOrdinaryLexicalBase || declaring.HasForeignHierarchy)
                throw new PyNotImplementedError("unsupported custom __setattr__");
            if (ReferenceEquals(setter, PyBaseObjectMethods.Unbound("__setattr__")))
                InitializeDataclassField(instance, name, value);
            else if (setter is null or PyNone)
                throw new PyTypeError("'NoneType' object is not callable");
            else if (setter is PyFunction or PyStaticMethod { Value: PyFunction } or PyClassMethod { Value: PyFunction })
                InvokeBound(setter, declaring, instance, [name, value], [], []);
            else
                throw new PyNotImplementedError("unsupported custom __setattr__");
            return;
        }
        InitializeDataclassField(instance, name, value);
    }

    // 相当于生成 frozen __init__ 内的 object.__setattr__：只跳过冻结检查，仍保留 property 协议。
    internal static void InitializeDataclassField(PyInstance instance, string name, object? value)
    {
        if (instance.Class.HasProperties
            && instance.Class.TryLookup(name, out PyClass owner, out object? raw)
            && raw is PyProperty property)
        {
            if (property.Setter is null)
            {
                throw new PyAttributeError(
                    $"property '{name}' of '{instance.Class.Name}' object has no setter"
                );
            }
            InvokeBound(property.Setter, owner, instance, [value], [], []);
            return;
        }
        if (instance.Class.HasSlotLayout)
        {
            if (instance.Class.TryLookup(name, out _, out object? fixedRaw) && fixedRaw is PyInstanceSlotDescriptor fixedSlot) fixedSlot.Write(instance, value);
            else if (!PySetterDescriptor.TryWrite(instance, fixedRaw, value)) instance.WriteSlotDictionaryField(name, value);
            return;
        }
        int slot = instance.Class.GetOrAddInstanceSlot(name);
        instance.SetSlot(slot, value);
    }

    private static object?[] Prepend(object? self, object?[] args)
    {
        var result = new object?[args.Length + 1];
        result[0] = self;
        Array.Copy(args, 0, result, 1, args.Length);
        return result;
    }
}

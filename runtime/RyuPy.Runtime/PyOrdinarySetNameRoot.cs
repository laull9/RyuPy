// 显式普通根类冷生命周期：完成真实 namespace 后才按 own 列表执行真实用户命名钩子。
#if NATIVE_ORDINARY_SET_NAME
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    private static PyClass? NameHookType(object? value) => value switch
    {
        PyInstance instance => instance.Class,
        PyNamedTupleInstance tuple => tuple.Class,
        PyBaseException exception => exception.PythonClass,
        _ => null,
    };

    private static bool TryNameHook(object? value, out PyClass? owner, out object? hook)
    {
        owner = null; hook = null;
        if (NameHookType(value) is not { } type || !type.TryLookup("__set_name__", out var found, out hook))
            return false;
        owner = found;
        return true;
    }

    private static bool OrdinaryNameHookType(PyClass type)
    {
        foreach (PyClass parent in type.MroClasses())
        {
            if (!parent.IsCompletedOrdinaryLexicalBase || parent.HasForeignHierarchy || parent.HasMultipleInheritance
                || parent.HasSlotLayout || parent.IsLexicalFactoryFamily || PyAbc.IsAbc(parent))
                return false;
        }
        return true;
    }

    private static PyInstance RequireNameHook(object? value, object? hook)
    {
        if (value is not PyInstance { ForeignInstance: null } descriptor || descriptor.GetType() != typeof(PyInstance)
            || !OrdinaryNameHookType(descriptor.Class)
            || descriptor.Class.TryLookup("__set__", out _, out _) || descriptor.Class.TryLookup("__delete__", out _, out _)
            || hook is not PyFunction { UsesSuper: false } function
            || PyFunctionDefinition.Source(function.Signature) is null)
            throw NameRootError("ordinary __set_name__ requires a local compiled descriptor function without data-descriptor layout");
        return descriptor;
    }

    internal void FinalizeOrdinarySetNameRoot()
    {
        if (!HasOrdinaryLexicalLayout || _ordinaryFinalized || _publication is not null || BaseClass is not null
            || HasMultipleInheritance || HasForeignHierarchy || HasSlotLayout || IsLexicalFactoryFamily || PyAbc.IsAbc(this))
            throw NameRootError("ordinary __set_name__ requires an uncommitted native root class");

        // 在原冷布局开始前核所有已知特殊值，避免先执行 cached_property.SetName，
        // 或给未验证的 foreign/typed/linked 布局发布命名钩子资格。
        bool hasHooks = false, incompatible = Attributes.ContainsKey("__slots__");
        foreach (object? raw in Attributes.Values)
        {
            if (raw is IPyForeignObject or PyInstance { ForeignInstance: not null } or PyBaseException { ForeignObject: not null }
                || raw is PyClass rawClass && !rawClass.IsCompletedOrdinaryLexicalBase)
                throw NameRootError("ordinary __set_name__ does not support foreign or special class values");
            // CP3.12 property自身也有命名槽；尚无真实名称状态，不能与用户hook乱序混合。
            if (raw is PyProperty or IPyNativeDescriptor
                || NameHookType(raw) is { } type && (type.TryLookup("__set__", out _, out _) || type.TryLookup("__delete__", out _, out _)))
                incompatible = true;
            if (!TryNameHook(raw, out _, out var hook)) continue;
            RequireNameHook(raw, hook);
            hasHooks = true;
        }
        if (hasHooks && incompatible)
            throw NameRootError("ordinary __set_name__ cannot mix unverified descriptor or slot layouts");

        // 复用已存在的真实类终结规则；不改普通类实例布局，也不调用旧发布入口。
        try { FinalizeOrdinaryConstruction(); }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
        if (!hasHooks) { CommitNativeBase(); return; }
        if (!IsCompletedOrdinaryLexicalBase || HasSlotLayout || IsLexicalFactoryFamily || _publication is not null)
            throw NameRootError("ordinary __set_name__ requires the completed ordinary root layout");

        // 先复制已完成 own 命名空间，回调增加/删除/替换 class 字段不能改变本次待命名项；
        // 每次从 descriptor 自身的真实类型查钩子，允许前面回调改变后续同一类型的函数。
        var snapshot = new List<KeyValuePair<string, object?>>(Attributes);
        foreach (var pair in snapshot)
        {
            if (!TryNameHook(pair.Value, out var methodOwner, out var hook)) continue;
            PyInstance descriptor = RequireNameHook(pair.Value, hook);
            try { PyObject.InvokeBound(hook, methodOwner!, descriptor, [this, pair.Key], [], []); }
            catch (PyBaseException callbackError)
            {
                // CP3.12 保留实际原异常并在真正的备注容器追加说明。
                // 追加本身失败时，新错误的 context 必须是 callbackError；不是用户 except，不切断传播。
                object? previous = PyErrors.EnterHandlerGuard(callbackError);
                try
                {
                    PyExceptionNotes.Add(callbackError,
                        $"Error calling __set_name__ on '{descriptor.Class.Name}' instance '{pair.Key}' in '{Name}'");
                }
                catch (PyBaseException noteError)
                {
                    throw (PyBaseException)PyErrors.PrepareRaise(noteError);
                }
                finally { PyErrors.LeaveHandler(previous); }
                throw;
            }
        }
        CommitNativeBase();
    }

    private static PyNotImplementedError NameRootError(string message) =>
        (PyNotImplementedError)PyErrors.PrepareRaise(new PyNotImplementedError(message));
}

public static partial class PyOps
{
    /// <summary>仅编译器已选择真实延后公开根类时进入；普通旧终结/类cell守卫保持不变。</summary>
    public static void FinalizeOrdinarySetNameRoot(object value)
    {
        if (value is not PyClass cls)
            throw (PyBaseException)PyErrors.PrepareRaise(new PyTypeError("ordinary __set_name__ finalization requires a class"));
        try { cls.FinalizeOrdinarySetNameRoot(); }
        catch
        {
            cls.AbortNativeBase();
            throw;
        }
    }
}
#endif

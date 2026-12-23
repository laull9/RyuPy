// 保留旧 class-cell 守卫；专用实例单基入口在原类填充后才执行继承回调。
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    /// <summary>旧 ABI 不授予子类回调能力；词法、无 cell 与动态基路径继续独立验证。</summary>
    public static void ClassCellGuard(object value)
    {
#if NATIVE_INT_SUBCLASS
        if (value is PyIntSubclass integer) { integer.Publish(); return; }
#endif
        var cls = GuardCellDescriptors(value);
        if (cls.Template is { } template) { template.Finish(cls); return; }
        if (cls.BaseClass is { } parent && parent.TryLookup("__init_subclass__", out _, out _))
            throw UnsupportedSubclassHook();
    }

    /// <summary>只在已验证的显式实例单基 cell 终结处调用；失败不得回滚已逃逸的真实 cell。</summary>
    public static void FinishSubclassCell(object cell, object value)
    {
        if (cell is not object?[] { Length: 1 } slot || slot[0] is not PyUnbound)
            throw new PyNotImplementedError("subclass cell must be fresh");
        var cls = GuardCellDescriptors(value);
        if (cls.BaseClass is not { } parent || !parent.TryLookup("__init_subclass__", out var owner, out var hook))
        {
            // 无继承回调时完全复用原布局和填充合同。
            PyOps.CellSet(cell, cls);
            return;
        }

        // 不调用 cls 自己新声明的钩子。仅接受实际 classmethod 包装的实例函数；
        // Legacy 函数没有获得 __class__ 捕获证明，原始函数、staticmethod 不可强塞 cls。
        if (hook is not PyClassMethod { Value: PyFunction { UsesSuper: false } fn }
            || fn.Body.Target is not PyFunctionOwner)
            throw UnsupportedSubclassHook();
        PyRuntimeBases.Validate(cls, allowDataclass: false);
        for (PyClass? current = cls; current is not null; current = current.BaseClass)
            if (!current.IsCompletedOrdinaryLexicalBase || current.HasSlotLayout
                || current.HasForeignHierarchy || current.HasMultipleInheritance || current.IsLexicalFactoryFamily)
                throw UnsupportedSubclassHook();

        PyOps.CellSet(cell, cls);
        // 忽略返回值，不吞异常。公开模块绑定只由 MIR 在全部装饰器成功后写入。
        PyObject.InvokeBound(fn, owner, cls, [], [], []);
    }

    private static PyNotImplementedError UnsupportedSubclassHook() =>
        new("class cell definitions with inherited __init_subclass__ hooks are not implemented");

    private static PyClass GuardCellDescriptors(object value)
    {
        if (value is not PyClass cls)
            throw new PyTypeError("class cell finalization requires an ordinary class");
        // CP只在字段值的真实类型链查__set_name__，不查值自身字典，也不按可调用性猜。
        foreach (object? attribute in cls.Attributes.Values)
        {
            PyClass? type = attribute switch
            {
                PyInstance instance => instance.Class,
                PyNamedTupleInstance tuple => tuple.Class,
                PyBaseException exception => exception.PythonClass,
                _ => null,
            };
            // 完成的外部真实构造已经消费专用 set_name 槽；纯原生类保留原禁域。
            if (!cls.HasCompletedForeignAncestor && type is not null && type.TryLookup("__set_name__", out _, out _))
                throw new PyNotImplementedError("class cell definitions with __set_name__ hooks are not implemented");
        }
        return cls;
    }
}

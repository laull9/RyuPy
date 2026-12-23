// 普通槽链仅从本次模块执行中的同一冷入口获得派生权限；不借用 ABC、动态类或菱形身份。
using System;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    private static object PrepareDeclaredSlotClass(string name, object?[] bases, string plan)
    {
        if (PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource { Source.IsInstance: false } owner
            || owner.NativeSlotBases?.ContainsKey(name) == true)
            throw SlotError();
        string[] keys = plan.Split(',');
        if (keys.Length != bases.Length + 1 || keys[0] != name || bases.Length > 1) throw SlotError();
        if (bases.Length != 0)
        {
            if (bases[0] is not PyClass parent || owner.NativeSlotBases is not { } slots
                || !slots.TryGetValue(keys[1], out var original) || !ReferenceEquals(parent, original)
                || !parent.IsCompletedOrdinaryLexicalBase || parent.HasMultipleInheritance
                || parent.HasForeignHierarchy || !parent.HasSlotLayout || parent.HasInstanceDictionary)
                throw SlotError();
            PyLexicalClassFactory.ValidateFamily(parent);
        }
        var cls = (PyClass)MakeClass(name, bases, null);
        cls.StageNativeBase(owner, name, bases, declaredSlots: true);
        return cls;
    }

    private static PyNotImplementedError SlotError() =>
        new("declared slots require ordinary local bases with frozen storage from this execution");
}

// 已证明的普通类槽布局：只消费定长纯字符串元组，完成全量检查后再安装原生描述符。
// 完整 Python 允许的任意迭代器、重名槽、私有名改写与父槽遮蔽仍需独立语义实现。
using System;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    // 上层先证明布局权限；这里只消费真实命名空间中确切的槽元组。
    // 不运行任意迭代器，不替换用户可见的声明；继承槽的原始 owner 仍由 FinalizeSlotLayout 冻结。
    private void ApplyDeclaredSlotLayout()
    {
        if (!Attributes.TryGetValue("__slots__", out object? raw) || EmptySlots(raw)) return;
        if (!HasOrdinaryLexicalLayout || HasForeignHierarchy || _slotLayoutReady || _nativeSlots is not null)
            throw new PyNotImplementedError("declared slots require a fresh ordinary layout");
        if (raw is not PyTuple tuple || raw.GetType() != typeof(PyTuple))
            throw new PyNotImplementedError("declared slots require a plain tuple");
        var fields = new string[tuple.Length];
        var used = new System.Collections.Generic.HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < fields.Length; i++)
        {
            if (tuple.Items[i] is not string name || name.Length == 0 || name.StartsWith("__", StringComparison.Ordinal)
                || char.IsAsciiDigit(name[0]) || !used.Add(name))
                throw new PyNotImplementedError("unsupported declared slot declaration");
            foreach (char c in name)
                if (c != '_' && !char.IsAsciiLetterOrDigit(c))
                    throw new PyNotImplementedError("unsupported declared slot identifier");
            if (Attributes.ContainsKey(name))
                throw new PyValueError($"'{name}' in __slots__ conflicts with class variable");
            foreach (var ancestor in MroClasses())
                if (!ReferenceEquals(ancestor, this) && ancestor._fixedSlotOwners.ContainsKey(name))
                    throw new PyNotImplementedError("shadowing inherited storage is not supported");
            fields[i] = name;
        }
        ConfigureNativeSlots(fields);
        Attributes["__slots__"] = tuple;
    }
}

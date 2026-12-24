// 普通 DAG 的冷父边凭据：沿原模块当前执行和冻结的实物回溯；布局、终结、C3 与热查找仍只有原有实现。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyModules
{
    private static void RequirePlainDagLayout(PyClass cls)
    {
        if (!cls.IsCompletedOrdinaryLexicalBase || cls.HasForeignHierarchy
            || (cls.HasSlotLayout
                && (!cls.HasReflectedDictionaryOnlyLayout || !cls.VerifyReflectedDictionaryOnlyLayout())
                && !cls.VerifyCachedDictionaryOnlyLayout()
                && !cls.VerifyLinkedMixedDictionaryLayout())
            || !cls.HasInstanceDictionary || cls.HasDictC3Layout || cls.IsSealedLocalDataclass || PyAbc.IsAbc(cls))
            throw InvalidLinked();
    }

    private static void ValidateLinkedDag(LinkedExecution destination, string[] keys, object?[] bases)
    {
        if (bases.Length == 0) return;
        var checkedObjects = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        int edges = bases.Length;
        for (int i = 0; i < bases.Length; i++) Check(keys[i + 1], bases[i]);

        void Check(string key, object? frozen)
        {
            string[] parts = key.Split('#');
            if (parts.Length != 2 || frozen is not PyClass cls) throw InvalidLinked();
            // 同一初始化使用调用者已证明的当前执行；跨单元仍只许可已完成来源，或原有限的早发根。
            var source = parts[0] == destination.Owner.Source!.InitialName ? destination
                : CurrentLinked(parts[0], null, parts[1], frozen);
            if (!source.Classes.TryGetValue(parts[1], out var member) || !ReferenceEquals(member.Value, cls)
                || !member.Plan.StartsWith("@live:", StringComparison.Ordinal)) throw InvalidLinked();
            // 地点、当前执行与具体值每条边均须核对；已审过的同一真实祖先才可以去重。
            if (!checkedObjects.Add(cls)) return;
            if (checkedObjects.Count >= 128 || (edges += member.Bases.Length) > 256) throw InvalidLinked();
            RequirePlainDagLayout(cls);
            var parents = PlanKeys(member.Plan, out _);
            if (parents.Length != member.Bases.Length + 1 || parents[0] != key) throw InvalidLinked();
            for (int i = 0; i < member.Bases.Length; i++) Check(parents[i + 1], member.Bases[i]);
        }
        // 原有 C3/单基构造与发布分别检验真实有序祖先、元数据与命名空间。
        foreach (object? value in bases)
        {
            var cls = (PyClass)value!;
            PyLexicalClassFactory.ValidateFamily(cls);
            cls.ValidateMiStructuralMetadata();
        }
    }
}

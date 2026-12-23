// 编译器仅为同模块普通菱形发射该冷入口。身份键是静态串常量，不读取可写类名或 globals。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>建立同次模块执行内经静态选择的普通菱形成员；仍由既有终结协议计算 C3。</summary>
    public static object PrepareSiblingClass(string name, object?[] bases, string expected)
    {
        if (expected.StartsWith("@view:", StringComparison.Ordinal))
            return PrepareNativeViewClass(name, bases, expected[6..]);
        if (expected.StartsWith("@template:", StringComparison.Ordinal))
            return PyDataclassTemplate.Prepare(name, bases, expected[10..]);
        if (expected.StartsWith("@slots:", StringComparison.Ordinal))
            return PrepareDeclaredSlotClass(name, bases, expected[7..]);
        if (expected.StartsWith("@linked:", StringComparison.Ordinal))
            return PyModules.PrepareLinked(name, bases, expected[8..]);
        if (PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource { Source.IsInstance: false } owner)
            throw SiblingError();
        var members = owner.NativeSiblingBases ??= new(StringComparer.Ordinal);
        // @roots 要求每一项来自本执行的不同、已终结、无普通父类的真实类。
        bool roots = expected.StartsWith("@roots:", StringComparison.Ordinal);
        string names = roots ? expected[7..] : expected;
        string[] keys = names.Length == 0 ? [] : names.Split(',');
        if (members.ContainsKey(name) || keys.Length != bases.Length
            || (roots ? keys.Length < 2 : keys.Length > 2)) throw SiblingError();
        HashSet<PyClass>? distinct = roots ? new(ReferenceEqualityComparer.Instance) : null;
        for (int i = 0; i < keys.Length; i++)
        {
            if (!members.TryGetValue(keys[i], out PyClass? expectedBase) || !ReferenceEquals(expectedBase, bases[i]))
                throw SiblingError();
            if (roots && (expectedBase.BaseClass is not null || !distinct!.Add(expectedBase))) throw SiblingError();
            ValidateSibling(expectedBase, members);
        }
        PyClass cls;
        if (roots || bases.Length == 2)
        {
            if (!roots && (bases is not [PyClass left, PyClass right] || ReferenceEquals(left, right)
                || left.BaseClass is null || !ReferenceEquals(left.BaseClass, right.BaseClass))) throw SiblingError();
            cls = new PyClass(name);
            cls.PrepareMultipleBases(bases);
            PyClassNamespaceMetadata.Capture(cls);
        }
        else
        {
            if (bases is [PyClass { BaseClass.BaseClass: not null }]) throw SiblingError();
            cls = (PyClass)MakeClass(name, bases, null);
        }
        cls.StageNativeBase(owner, name, bases);
        return cls;
    }

    private static void ValidateSibling(PyClass parent, Dictionary<string, PyClass> members)
    {
        int depth = 0;
        for (PyClass? current = parent; current is not null; current = current.BaseClass)
        {
            if (++depth > 3 || !current.IsCompletedOrdinaryLexicalBase || current.HasMultipleInheritance
                || current.HasForeignHierarchy || PyAbc.IsAbc(current) || !members.ContainsValue(current))
                throw SiblingError();
            foreach (string key in current.Attributes.Keys)
                if (key is "__base__" or "__bases__" or "__mro__" or "__slots__" or "__new__" or "__class__")
                    throw SiblingError();
        }
        PyLexicalClassFactory.ValidateFamily(parent);
    }

    private static PyNotImplementedError SiblingError() =>
        new("native sibling diamond requires the frozen plain classes of this module execution");
}

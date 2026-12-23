// 原生普通根类的 slots=True：装饰旧类后按相同基类重建新类型，绝不拿旧类做父类。
// 生成的函数、字段表与注解是浅复制；自定义方法及其词法 cell 未开放；真实字段由新 owner 的成员描述符持有。
using System;

namespace RyuPy.Runtime;

internal readonly record struct PyDataclassSlots(bool Init, bool Eq, bool MatchArgs, bool KeywordOnly, bool ReplaceType = true)
{
    internal static void Validate(PyClass cls)
    {
        if (cls.Attributes.ContainsKey("__slots__"))
            throw new PyTypeError($"{cls.Name} already specifies __slots__");
        if (!cls.IsCompletedOrdinaryLexicalBase || cls.BaseClass is not null || cls.HasMultipleInheritance
            || cls.HasForeignHierarchy || cls.IsLexicalFactoryFamily || cls.HasSlotLayout)
            throw new PyNotImplementedError("slots dataclass requires an ordinary root class");
        foreach (var pair in cls.Attributes)
        {
            if (pair.Key is "__new__" or "__init_subclass__" or "__setattr__" or "__delattr__"
                or "__getattribute__" or "__getattr__" or "__dict__" or "__weakref__" or "__class__"
                || pair.Value is IPyNativeDescriptor or PyInstance or PyFunction or PyProperty or PyClassMethod or PyStaticMethod)
                throw new PyNotImplementedError("slots dataclass with custom protocols is not supported");
        }
        if (!cls.Attributes.TryGetValue("__annotations__", out object? raw)) return;
        if (raw is not PyDict annotations) throw new PyNotImplementedError("slots dataclass annotations require a dict");
        foreach (object? key in annotations.Keys)
        {
            if (key is not string name || name.Length == 0 || name.StartsWith("__", StringComparison.Ordinal)
                || annotations.Get(name) is not (PyType or PyClass or PyNativeType)
                || !IsFieldName(name))
                throw new PyNotImplementedError("unsupported slots dataclass field");
        }
    }

    // 手工构造的 __annotations__ 不一定来自合法字段声明，不接受任意字符串作槽名。
    internal static bool IsFieldName(string name)
    {
        if (char.IsAsciiDigit(name[0])) return false;
        foreach (char c in name) if (c != '_' && !char.IsAsciiLetterOrDigit(c)) return false;
        return true;
    }

    internal static PyClass Replace(PyClass original, string[] fields)
    {
        var result = new PyClass(original.Name) { BaseClass = original.BaseClass, Template = original.Template?.Replacement() };
        foreach (var pair in original.Attributes) result.Attributes.Add(pair.Key, pair.Value);
        result.ConfigureNativeSlots(fields);
        PyOps.FinalizeOrdinaryClass(result);
        if (result.Template is not null) PyModuleInstances.ClassCellGuard(result);
        result.DataclassFields = fields;
        result.DataclassFrozen = original.DataclassFrozen;
        result.DataclassActive = true;
        result.DataclassSlotsReplacement = true;
        result.ConstructionLayoutChanged();
        result.Template?.Publish(result);
        return result;
    }
}

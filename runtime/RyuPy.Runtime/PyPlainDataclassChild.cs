// 未再次装饰的数据类子类沿用真实根对象的构造方法和字段映射；不复制类字典或构造快计划。
namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool InheritsPlainDataclass { get; private set; }

    // 要求本机装饰器生成的原始初始化函数；同名类、手写属性或后改绑的初始化函数均不算证明。
    internal bool IsPlainDataclassRoot
    {
        get
        {
            if (PyProvider.Current is not null || !DataclassActive || DataclassFrozen || DataclassSlotsReplacement || Template is not null
                || BaseClass is not null || BuiltinBase is not null || ExceptionFactory is not null
                || HasMultipleInheritance || HasSlotLayout || HasForeignHierarchy || HasEnumMetadata
                || IsNativeRuntimeClass || IsLexicalFactoryFamily || IsSealedLocalDataclass || !_ordinaryFinalized
                || _dataclassGeneratedInit is null || !Attributes.TryGetValue("__init__", out var init)
                || !ReferenceEquals(init, _dataclassGeneratedInit)
                || !Attributes.TryGetValue("__dataclass_fields__", out var fields) || fields is not PyDict)
                return false;
            foreach (string name in Attributes.Keys)
                if (name == "__slots__" || (UnsupportedDataclassHook(name)
                    && name is not ("__init__" or "__dataclass_fields__"))) return false;
            return true;
        }
    }

    private void FinalizePlainDataclassChild(PyClass parent)
    {
        if (!parent.IsPlainDataclassRoot || HasMultipleInheritance || IsLexicalFactoryFamily
            || HasForeignHierarchy || HasSlotLayout || Attributes.ContainsKey("__slots__"))
            throw new PyNotImplementedError("only a direct ordinary child of a mutable generated-init dataclass is supported");
        foreach (var pair in Attributes)
            if ((UnsupportedDataclassHook(pair.Key) && pair.Key != "__init__")
                || pair.Value is IPyNativeDescriptor or PyProperty or PyInstance)
                throw new PyNotImplementedError("custom dataclass child layout hooks are not supported");
        if (Attributes.ContainsKey("__eq__") && !Attributes.ContainsKey("__hash__"))
            SetAttr("__hash__", PyNone.Instance);
        DataclassFields = parent.DataclassFields;
        InheritsPlainDataclass = DataclassActive = _ordinaryFinalized = true;
        ConstructionLayoutChanged();
    }
}

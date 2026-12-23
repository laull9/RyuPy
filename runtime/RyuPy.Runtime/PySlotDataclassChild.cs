// 只修复普通单继承表达式已可达的固定槽数据类子类，不放宽动态或词法基类入口。
// 未再次装饰的子类沿用父类函数和元数据，自有注解不参加生成构造器。
namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool InheritsSlotDataclass => DataclassActive && !DataclassSlotsReplacement && Template is null
        && BaseClass is { DataclassSlotsReplacement: true };

    private static bool UnsupportedDataclassHook(string name) => name is
        "__new__" or "__init__" or "__init_subclass__" or "__getattribute__" or "__getattr__"
        or "__setattr__" or "__delattr__" or "__class__" or "__classcell__" or "__weakref__"
        or "__dataclass_fields__" or "__bases__" or "__mro__";

    private void FinalizeSlotDataclassChild(PyClass parent)
    {
        if (parent.InheritsSlotDataclass || HasMultipleInheritance || IsLexicalFactoryFamily
            || HasForeignHierarchy || !HasOrdinaryLexicalLayout || Attributes.ContainsKey("__slots__"))
            throw new PyNotImplementedError("only a direct ordinary child of a slots dataclass is supported");
        foreach (var pair in Attributes)
        {
            if (UnsupportedDataclassHook(pair.Key) || pair.Value is PyFunction or IPyNativeDescriptor
                or PyInstance or PyProperty or PyStaticMethod or PyClassMethod)
                throw new PyNotImplementedError("custom slots dataclass child protocols are not supported");
        }
        // 从父类已冻结布局复制槽 owner，不能重新解释现有 __slots__ 元数据。
        // 固定槽优先于实例字典；不把 __dataclass_fields__ 或 __slots__ 写入子类。
        if (Attributes.ContainsKey("__eq__") && !Attributes.ContainsKey("__hash__"))
            SetAttr("__hash__", PyNone.Instance);
        FinalizeSlotLayout();
        DataclassFields = parent.DataclassFields;
        DataclassFrozen = parent.DataclassFrozen;
        DataclassActive = true;
        _ordinaryFinalized = true;
        ConstructionLayoutChanged();
    }
}

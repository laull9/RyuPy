// 普通函数完成实际绑定后，其 owner 字段优先于函数字典，不询问用户的 __self__ 或 __class__。
#if NATIVE_BOUND_METHOD_OWNER
namespace RyuPy.Runtime;

internal static class PyBoundMethodOwner
{
    internal static bool Accepts(PyBoundMethod method) =>
        method.Target is PyFunction && Local(method.Owner) && method.Self switch
        {
            PyClass cls => Local(cls),
            PyInstance item when item.GetType() == typeof(PyInstance) && item.ForeignInstance is null => Local(item.Class),
            _ => false,
        };

    // 外部真实对象、固有布局及标准库特有协议保留原有归属，不以展示名称来认证。
    private static bool Local(PyClass cls) => cls.ForeignClass is null && !cls.HasForeignHierarchy
        && cls.BuiltinBase is null && !cls.HasStringLayout && !cls.HasListLayout && !cls.HasDictLayout
        && cls.ExceptionFactory is null && cls.NamedTupleLayout is null && !cls.IsTypingIoFamily
        && !cls.IsTypingGenericFamily && !cls.HasEnumMetadata;
}
#endif

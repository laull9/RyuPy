// 普通函数完成实际绑定后，其 owner 字段优先于函数字典，不询问用户的 __self__ 或 __class__。
namespace RyuPy.Runtime;

internal static class PyBoundMethodOwner
{
    internal static object? ReadFallback(PyBoundMethod method, string name)
    {
        if (name == "__self__" && Accepts(method)) return method.Self;
        return PyTypingIo.BoundMetadata(method, name);
    }
    // 只从原有写/删失败的 default 臂进入，不在成功的实例/类/函数属性写路径探测方法。
    internal static PyAttributeError MutationError(object? value, string name) =>
        value is PyBoundMethod method && name is ("__self__" or "__func__") && Accepts(method)
            ? new PyAttributeError("readonly attribute")
            : new PyAttributeError($"'{PyRepr.TypeName(value)}' object has no attribute '{name}'");

    private static bool Accepts(PyBoundMethod method) =>
        method.Target is PyFunction && (method.Self is PyBaseException error
            ? PyExceptionInitializer.IsBoundOwner(method.Owner, error)
            : Local(method.Owner) && (method.Self switch
            {
                PyClass cls => Local(cls),
                PyInstance item when item.GetType() == typeof(PyInstance) && item.ForeignInstance is null => Local(item.Class),
                _ => false,
            }));

    // 外部真实对象、固有布局及标准库特有协议保留原有归属，不以展示名称来认证。
    private static bool Local(PyClass cls) => cls.ForeignClass is null && !cls.HasForeignHierarchy
        && cls.BuiltinBase is null && !cls.HasStringLayout && !cls.HasListLayout && !cls.HasDictLayout
        && cls.ExceptionFactory is null && cls.NamedTupleLayout is null && !cls.IsTypingIoFamily
        && !cls.IsTypingGenericFamily && !cls.HasEnumMetadata;
}

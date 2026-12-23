// 普通函数完成实际绑定后，其 owner 字段优先于函数字典，不询问用户的 __self__ 或 __class__。
namespace RyuPy.Runtime;

internal static class PyBoundMethodOwner
{
    internal static object? ReadFallback(PyBoundMethod method, string name)
    {
        if (name is ("__self__" or "__class__") && Accepts(method))
            return name == "__self__" ? method.Self : PyType.Get("method");
        return PyTypingIo.BoundMetadata(method, name);
    }
    // 只从原有写/删失败的 default 臂进入，不在成功的实例/类/函数属性写路径探测方法。
    internal static PyBaseException MutationError(object? receiver, string name, object? value = null, bool deleting = false)
    {
        if (receiver is PyBoundMethod method && name is ("__self__" or "__func__" or "__class__") && Accepts(method))
        {
            if (name == "__class__")
                return deleting ? new PyTypeError("can't delete __class__ attribute")
                    : PyFunction.ImmutableClassAssignment(value);
            return new PyAttributeError("readonly attribute");
        }
        return new PyAttributeError($"'{PyRepr.TypeName(receiver)}' object has no attribute '{name}'");
    }

    private static bool Accepts(PyBoundMethod method) =>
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

// 精确原生模块身份；PyOps.IsModule 是历史方法捕获 ABI，不是 Python 类型判断。
using System;

namespace RyuPy.Runtime;

internal static class PyModuleIdentity
{
    internal static readonly PyType Root = PyType.Get("module");

    internal static void Assign(object? value)
    {
        // 精确根重设为自身合法，不改字典，不把同名普通类当作模块布局。
        if (ReferenceEquals(value, Root)) return;
        if (value is IPyForeignObject or PyClass { ForeignClass: not null })
            throw (PyBaseException)PyErrors.PrepareRaise(
                new PyNotImplementedError("foreign module class assignment is not supported"));
        throw (PyBaseException)PyErrors.PrepareRaise(new PyTypeError(
            value is PyType or PyClass or PyNativeType or PyTypedDictType
                ? "__class__ assignment only supported for mutable types or ModuleType subclasses"
                : $"__class__ must be set to a class, not '{PyRepr.TypeName(value)}' object"));
    }
}

// 可写 TypeVar 和生成器上下文字段不参与隐式特殊协议；其余 native 维持既有类型入口。
namespace RyuPy.Runtime;

public static partial class PyObject
{
    internal static bool TryGetNativeSpecial(PyNativeObject value, string name, out object? callable)
    {
#if NATIVE_INT_SUBCLASS
        if (value is PyIntSubclass.Value integer) return integer.TrySpecial(name, out callable);
        if (value is PyIntSubclass) { callable = null; return false; }
#endif
        // _local 的实例字典即使显式写入同名属性也不提供隐式协议。
        if (value is PyExplicitMethod bound) return bound.TrySpecial(name, out callable);
        if (value is PyThreadLocal) { callable = null; return false; }
        if (value is PyTypingTypeVar variable) return variable.TryGetSpecial(name, out callable);
        try { callable = value is PyGeneratorContext context ? context.GetTypeMethod(name) : value.GetAttr(name); return true; }
        catch (PyAttributeError) { callable = null; return false; }
    }
}

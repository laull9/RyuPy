// 矩阵乘法只通过类型槽实现，不假设容器布局、形状或返回类型。
namespace RyuPy.Runtime;

public static partial class PyOps
{
    private static PyClass? MatrixClass(object value) => value switch
    {
        IPyForeignObject or PyInstance { ForeignInstance: not null } or PyNativeObject or PyNamedTupleInstance =>
            throw PyDictLayout.Own(new PyNotImplementedError("foreign or native matrix product slots are not supported")),
        PyInstance instance => instance.Class,
        PyBaseException error => error.PythonClass,
        _ => null,
    };

    private static object? MatrixSlot(PyClass? cls, string name)
    {
        if (cls is null || !cls.TryLookup(name, out _, out var raw)) return PyUnbound.Instance;
        // 只比较普通类型函数的实际身份；任意描述符的类型访问可能执行用户代码。
        if (raw is not (PyFunction or PyNone))
            throw PyDictLayout.Own(new PyNotImplementedError("custom matrix product descriptors are not supported"));
        return raw;
    }

    private static bool TryMatrixSlot(object self, PyClass? cls, string name, object other, out object? result)
    {
        result = null;
        return MatrixSlot(cls, name) is not PyUnbound && PyObject.TryMethod1(self, name, other, out result)
            && result is not PyNotImplemented;
    }

    private static object MatrixProduct(object a, object b, bool inplace)
    {
        PyClass? left = MatrixClass(a), right = MatrixClass(b);
        if (inplace && TryMatrixSlot(a, left, "__imatmul__", b, out var updated)) return updated!;
        bool same = left is not null && ReferenceEquals(left, right);
        // 严格子类只有覆盖了反射实现才优先。已尝试的反射槽返回 NotImplemented 后不再重试。
        bool rightFirst = !same && left is not null && right is not null && right.IsSubclassOf(left)
            && !ReferenceEquals(MatrixSlot(right, "__rmatmul__"), MatrixSlot(left, "__rmatmul__"));
        if (rightFirst && TryMatrixSlot(b, right, "__rmatmul__", a, out var first)) return first!;
        if (TryMatrixSlot(a, left, "__matmul__", b, out var forward)) return forward!;
        if (!same && !rightFirst && TryMatrixSlot(b, right, "__rmatmul__", a, out var reverse)) return reverse!;
        throw BinaryTypeError("@", a, b, inplace);
    }
}

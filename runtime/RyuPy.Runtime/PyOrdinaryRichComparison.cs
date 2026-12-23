// 普通对象富比较的唯一原始值协议；operator 保留结果，旧 bool ABI 只在出口求真值。
namespace RyuPy.Runtime;

internal static class PyOrdinaryRichComparison
{
    internal static bool TryCompare(int op, object left, object right, out object? value)
    {
        value = null;
        bool a = Ordinary(left), b = Ordinary(right);
        // 原有普通布局不变。只为显式排序的真实直接Enum成员补原始结果语义，不把枚举当普通类或开放eq/hash。
        bool ordinary = (a || b) && Eligible(left) && Eligible(right);
        bool enumLeft = false, enumRight = false;
        if (!ordinary)
        {
            if (op is not (PyOps.Lt or PyOps.Le or PyOps.Gt or PyOps.Ge)) return false;
            enumLeft = PyEnum.IsPlainOrderingMember(left);
            enumRight = PyEnum.IsPlainOrderingMember(right);
            if (!enumLeft && !enumRight) return false;
        }
        string forward = op switch { PyOps.Eq => "__eq__", PyOps.Ne => "__ne__", PyOps.Lt => "__lt__",
            PyOps.Le => "__le__", PyOps.Gt => "__gt__", PyOps.Ge => "__ge__", _ => "" };
        if (forward.Length == 0) return false;
        string reflected = op switch { PyOps.Lt => "__gt__", PyOps.Le => "__ge__",
            PyOps.Gt => "__lt__", PyOps.Ge => "__le__", _ => forward };
        if (!ordinary)
        {
            // 与既有无覆盖Enum行为分隔：只有本次实际参与的类槽才引入新协议，不触发实例上的同名属性。
            if ((!enumLeft || !((PyInstance)left).Class.Attributes.ContainsKey(forward))
                && (!enumRight || !((PyInstance)right).Class.Attributes.ContainsKey(reflected))) return false;
            // 保留其它特殊布局的拒绝。不退回可能提前求真值的旧比较入口，也不执行未验证混合槽。
            if ((!enumLeft && !Eligible(left)) || (!enumRight && !Eligible(right)))
                throw new PyNotImplementedError("plain Enum ordering with this special layout is not supported");
        }
        bool rightFirst = a && b && !ReferenceEquals(((PyInstance)left).Class, ((PyInstance)right).Class)
            && ((PyInstance)right).Class.IsSubclassOf(((PyInstance)left).Class);
        if (rightFirst && Invoke(right, reflected, left, out value)) return true;
        if (Invoke(left, forward, right, out value)) return true;
        if (!rightFirst && Invoke(right, reflected, left, out value)) return true;
        if (op is PyOps.Eq or PyOps.Ne)
        {
            value = PyOps.BoxBool(op == PyOps.Eq ? ReferenceEquals(left, right) : !ReferenceEquals(left, right));
            return true;
        }
        string symbol = op switch { PyOps.Lt => "<", PyOps.Le => "<=", PyOps.Gt => ">", _ => ">=" };
        throw new PyTypeError($"'{symbol}' not supported between instances of '{PyRepr.TypeName(left)}' and '{PyRepr.TypeName(right)}'");
    }

    private static bool Ordinary(object value) => value is PyInstance && value.GetType() == typeof(PyInstance)
        && ((PyInstance)value).Class.HasOrdinaryLexicalLayout;
    // slice 与 dict 视图有明确的混合比较保护/表达式 ABI 拒绝；不能先执行用户回调绕过它们。
    private static bool Eligible(object value) => (value is not PyInstance && value is not PyNativeObject
        && value is not PyBaseException && value is not PySlice && value is not PyDictView) || Ordinary(value);
    private static bool Invoke(object self, string name, object other, out object? value)
    {
        if (PyObject.TryMethod1(self, name, other, out value)) return value is not PyNotImplemented;
        // object.__ne__ 的默认委托仅在 __ne__ 缺席时存在，显式 NI 不应偷偷回退同侧 eq。
        if (name == "__ne__" && PyObject.TryMethod1(self, "__eq__", other, out value))
        {
            if (value is PyNotImplemented) return false;
            value = PyOps.BoxBool(!PyOps.Truthy(value));
            return true;
        }
        return false;
    }
}

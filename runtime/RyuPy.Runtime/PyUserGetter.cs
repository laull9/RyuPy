// 已有的有限用户描述符 getter 绑定，供冷的显式属性读取和同步资源特殊方法查找共用。
// 不从实例字典获取 __get__，不执行任意描述符的 class 构建协议，不加入普通查找热路径。
namespace RyuPy.Runtime;

internal readonly record struct PyUserGetter(PyInstance Instance, PyClass Owner, object? Method)
{
    internal static bool TryResolve(object? raw, out PyUserGetter result)
    {
        if (raw is PyInstance { ForeignInstance: null } instance
            && instance.Class.TryLookup("__get__", out PyClass owner, out object? method))
        {
            result = new(instance, owner, method);
            return true;
        }
        result = default;
        return false;
    }

    // 已知消费端特殊槽共用同一有限普通类授权；不赋予全局属性/类生命周期权限。
    internal object? InvokeOrdinary(object receiver, string unsupported)
    {
        if (receiver is not PyInstance { ForeignInstance: null, Class:
                { IsCompletedOrdinaryLexicalBase: true, HasForeignHierarchy: false } } ordinary
            || ordinary.GetType() != typeof(PyInstance)
            || Instance.GetType() != typeof(PyInstance)
            || !Instance.Class.IsCompletedOrdinaryLexicalBase
            || Instance.Class.HasForeignHierarchy
            || Instance.Class.TryLookup("__set_name__", out _, out _))
            throw (PyBaseException)PyErrors.PrepareRaise(new PyNotImplementedError(unsupported));
        return Invoke(ordinary, ordinary.Class, unsupported);
    }

    internal object? Invoke(object receiver, PyClass actualType, string unsupported)
    {
        Instance.Class.GuardInheritedGenericProtocol("__get__");
        if (Method is not PyFunction)
            throw (PyBaseException)PyErrors.PrepareRaise(new PyNotImplementedError(unsupported));
        // 一个真实 getter 调用；返回任意对象，由后续 call 或读取规则决定是否有效。
        return PyObject.InvokeBound(Method, Owner, Instance, [receiver, actualType], [], []);
    }
}

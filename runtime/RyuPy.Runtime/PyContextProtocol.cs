// with与ContextDecorator共用的类型槽查找：绑定时固定接收者，实例字段不会替换进入/退出逻辑。
namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>查找并绑定上下文类型方法；绑定发生在进入前，返回值留到调用时校验可调用性。</summary>
    /// <param name="receiver">上下文管理器。</param>
    /// <param name="name">__enter__或__exit__。</param>
    public static object? ContextMethod(object? receiver, string name)
    {
        if (receiver is PyHTTPError httpError) return httpError.Attribute(name);
        if (receiver is PyNativeObject native && PyObject.TryGetNativeSpecial(native, name, out object? method))
            return method;
        if (receiver is PyInstance { ForeignInstance: PyNativeObject foreign } && PyObject.TryGetNativeSpecial(foreign, name, out object? foreignMethod))
            return foreignMethod;
        if (receiver is PyInstance instance)
        {
            if (instance.Class.HasDictC3Layout && instance.Class.TryResolveDictC3(name, out var resolved))
                return resolved.Bind(instance);
            instance.Class.GuardInheritedGenericProtocol(name);
            if (instance.Class.TryLookup(name, out PyClass owner, out object? raw))
                return BindContext(raw, owner, instance, name);
        }
        if (receiver is PyBaseException { PythonClass: not null } error
            && error.PythonClass.TryLookup(name, out PyClass errorOwner, out object? errorRaw))
            return BindContext(errorRaw, errorOwner, error, name);
        bool asynchronous = name is "__aenter__" or "__aexit__";
        string suffix = name is "__exit__" or "__aexit__" ? $" (missed {name} method)" : "";
        string protocol = asynchronous ? "asynchronous context manager" : "context manager";
        throw new PyTypeError($"'{PyRepr.TypeName(receiver)}' object does not support the {protocol} protocol{suffix}");
    }

    // property的getter也属于类型描述符绑定，必须在进入之前求值，且只执行一次。
    private static object? BindContext(object? raw, PyClass owner, object receiver, string name)
    {
        if (raw is PyProperty property)
        {
            if (property.Getter is null) throw new PyAttributeError($"property '{name}' has no getter");
            return PyObject.InvokeBound(property.Getter, owner, receiver, [], [], []);
        }
        // 同步特殊方法在类链上取得 descriptor，实例字段不得替换它。
        // 只在普通真实布局上消费既有受限 getter 协议，保留非普通/类定义期生命周期边界。
        if (name is ("__enter__" or "__exit__") && PyUserGetter.TryResolve(raw, out var getter))
        {
            const string unsupported = "context method descriptor requires ordinary getter without __set_name__";
            if (receiver is not PyInstance { ForeignInstance: null, Class:
                    { IsCompletedOrdinaryLexicalBase: true, HasForeignHierarchy: false } } ordinary
                || ordinary.GetType() != typeof(PyInstance)
                || getter.Instance.GetType() != typeof(PyInstance)
                || !getter.Instance.Class.IsCompletedOrdinaryLexicalBase
                || getter.Instance.Class.HasForeignHierarchy
                || getter.Instance.Class.TryLookup("__set_name__", out _, out _))
                throw (PyBaseException)PyErrors.PrepareRaise(new PyNotImplementedError(unsupported));
            // getter 的定义 owner 与实参 owner 不同：继承时实际接收者类型必须是 derived。
            return getter.Invoke(ordinary, ordinary.Class, unsupported);
        }
        return PyObject.Bind(raw, owner, receiver);
    }
}

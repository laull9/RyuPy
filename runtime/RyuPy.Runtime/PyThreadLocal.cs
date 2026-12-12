using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

// 仅 _thread._local 精确基类。线程退出时释放 TLS 根，local 提前死亡时由弱身份键解除值。
// 不使用可复用线程号，也不随 ExecutionContext 跨线程流动；同线程后续工作项应看到原字典。
internal sealed class PyThreadLocal : PyNativeObject
{
    [ThreadStatic] private static ConditionalWeakTable<PyThreadLocal, PyDict>? dictionaries;
    private PyDict Current => (dictionaries ??= new()).GetValue(this, static _ => new PyDict());

    internal static readonly PyNativeType Type = CreateType();
    public override string TypeName => "_thread._local";

    private PyThreadLocal() { }

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("_local", "_thread", Create, static x => x is PyThreadLocal);
        type.SetAttr("__class__", PyType.Get("type"));
        type.SetAttr("__base__", PyBaseObject.Type);
        type.SetAttr("__bases__", new PyTuple([PyBaseObject.Type]));
        type.SetAttr("__mro__", new PyTuple([type, PyBaseObject.Type]));
        type.SetAttr("__doc__", "Thread-local data");
        return type;
    }

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);

    private static object Create(object?[] args, string[] names, object?[] values)
    {
        if (args.Length != 0 || names.Length != 0)
            throw Own(new PyTypeError("Initialization arguments are not supported"));
        return new PyThreadLocal();
    }

    public override object? GetAttr(string name)
    {
        PyDict dict = Current;
        if (name == "__dict__") return dict;
        // _local 优先看当前线程字典，显式读取 __class__ 也可被遮蔽；type 仍看真实布局。
        if (dict.TryGet(name, out object? value)) return value;
        return name switch
        {
            "__class__" => Type,
            "__module__" or "__doc__" => Type.GetAttr(name),
            _ => throw Own(Missing(name)),
        };
    }

    private static PyAttributeError ReadOnly() =>
        Own(new PyAttributeError("'_thread._local' object attribute '__dict__' is read-only"));

    public override void SetAttr(string name, object? value)
    {
        if (name == "__dict__") throw ReadOnly();
        if (name == "__class__")
            throw Own(new PyTypeError(value is PyType or PyNativeType or PyClass
                ? "__class__ assignment only supported for mutable types or ModuleType subclasses"
                : $"__class__ must be set to a class, not '{PyRepr.TypeName(value)}' object"));
        Current.Set(name, value);
    }

    public override void DelAttr(string name)
    {
        if (name == "__dict__") throw ReadOnly();
        if (name == "__class__") throw Own(new PyTypeError("can't delete __class__ attribute"));
        if (!Current.DeleteIfPresent(name)) throw Own(Missing(name));
    }
}

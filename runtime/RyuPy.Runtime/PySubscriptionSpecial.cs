// 普通用户实例订阅读取的冷 fallback。精确内建容器、其它私有 indexed/iter 协议不经过此入口。
namespace RyuPy.Runtime;

public static partial class PyOps
{
    // 与原 TryMethod1 形状一致；GetItem 内建快速匹配全部保留，只替换其最后的 fallback。
    private static bool TrySubscriptionSpecial(object? receiver, string name, object? key, out object? result)
    {
        if (receiver is not PyInstance { ForeignInstance: null } instance
            || instance.GetType() != typeof(PyInstance) || instance.Class.HasDictC3Layout)
            return PyObject.TryMethod1(receiver, name, key, out result);
        instance.Class.GuardInheritedGenericProtocol(name);
        if (!instance.Class.TryLookup(name, out PyClass owner, out object? raw))
        {
            result = null;
            return false;
        }
        if (raw is PyInstance && PyUserGetter.TryResolve(raw, out var getter))
        {
            object? callable = getter.InvokeOrdinary(instance, "subscription descriptor requires ordinary getter without __set_name__");
            // 下标实参保持原对象；getter 只运行一次，返回已绑定方法时不再注入 container。
            result = CallValue(callable, [key], [], []);
        }
        else
        {
            // 既有真实函数及其它受支持的非 getter 槽保留原绑定行为。
            result = PyObject.InvokeBound(raw, owner, instance, [key], [], []);
        }
        return true;
    }
}

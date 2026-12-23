// 真实普通实例的既有 next 槽：每次按类型链取得实际方法，不重绑 getter 返回值。
// 仅供明确接入的推进消费端；不改变 __iter__、indexed fallback、普通属性或其它私有消费协议。
namespace RyuPy.Runtime;

internal static class PyIteratorNext
{
    internal static bool TryCall(PyInstance instance, out object? value)
    {
        // 非普通布局、外部桥和已有特殊族严格保留原查找入口。
        if (instance.GetType() != typeof(PyInstance) || instance.ForeignInstance is not null || instance.Class.HasDictC3Layout)
            return PyObject.TryMethod(instance, "__next__", [], out value);
        instance.Class.GuardInheritedGenericProtocol("__next__");
        if (!instance.Class.TryLookup("__next__", out PyClass owner, out object? raw))
        {
            value = null;
            return false;
        }
        if (raw is PyInstance && TryDescriptor(instance, raw, out value)) return true;
        // 普通函数和既有槽仍走原直接调用，不创建中间绑定方法。
        value = PyObject.InvokeBound(raw, owner, instance, [], [], []);
        return true;
    }

    internal static bool TryDescriptor(PyInstance instance, object? raw, out object? value)
    {
        if (!PyUserGetter.TryResolve(raw, out var getter))
        {
            value = null;
            return false;
        }
        object? callable = getter.InvokeOrdinary(instance, "next slot descriptor requires ordinary getter without __set_name__");
        // 不捕获 StopIteration；由已存在的 public next 或消费器处理原异常、终值或 fallback。
        value = PyOps.CallValue(callable, [], [], []);
        return true;
    }
}

// 普通类的只写描述符：只消费真实类型链上的普通函数，不执行用户查找、不从实例字段推断协议。
// 无 __get__ 的读取仍优先实例字典；赋值和删除在字典之前处理。
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal static class PySetterDescriptor
{
    internal static bool Supports(object? raw)
    {
        if (raw is not PyInstance { ForeignInstance: null, Class: { IsCompletedOrdinaryLexicalBase: true,
                HasForeignHierarchy: false } type }) return false;

        // 冷验证可能正在检查描述符自己所在的类。不能用 TryLookup 递归进入词法能力守卫。
        var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        bool found = false;
        foreach (PyClass current in type.MroClasses())
        {
            if (!seen.Add(current) || !current.IsCompletedOrdinaryLexicalBase)
                return false;
            var items = current.Attributes;
            if (items.ContainsKey("__get__") || items.ContainsKey("__delete__") || items.ContainsKey("__set_name__"))
                return false;
            if (!found && items.TryGetValue("__set__", out object? setter))
            {
                if (setter is not PyFunction) return false;
                found = true;
            }
        }
        return found;
    }

    // 接收者的词法守卫已按全局类版本验证协议。再次查真实定义类以观察合法重绑并保留 super 上下文。
    internal static bool TryWrite(PyInstance receiver, object? raw, object? value)
    {
        if (!receiver.Class.IsLexicalFactoryFamily || raw is not PyInstance descriptor
            || !descriptor.Class.TryLookup("__set__", out PyClass owner, out object? setter)) return false;
        PyObject.InvokeBound(setter, owner, descriptor, [receiver, value], [], []);
        return true;
    }
}

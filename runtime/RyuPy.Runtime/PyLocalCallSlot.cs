// callable(x) 查询类型槽是否存在；x(...) 才绑定真实槽、执行描述符并消费调用参数。
using System;

namespace RyuPy.Runtime;

internal static class PyLocalCallSlot
{
    [ThreadStatic] private static int depth;

    // 此切限普通本地布局。外部镜像、C 扩展与需要自身转换协议的原生布局保留原分派。
    internal static bool Owns(PyInstance item) => item.GetType() == typeof(PyInstance)
        && item.ForeignInstance is null && !item.Class.HasForeignHierarchy && item.Class.ForeignClass is null
        && item.Class.BuiltinBase is null && !item.Class.IsTypingIoFamily && !item.Class.IsTypingGenericFamily
        && !item.Class.HasEnumMetadata && item.Class.NamedTupleLayout is null;

    internal static object? Invoke(object? raw, PyClass owner, PyInstance self,
        object?[] args, string[] names, object?[] values)
    {
        // 纯原生回调链可能完全不进入编译函数，因此不能只依赖 Python frame 深度。
        if (depth >= Math.Min(256L, PyTraceback.NativeRecursionLimit))
            throw (PyRecursionError)PyErrors.PrepareRaise(new PyRecursionError("maximum recursion depth exceeded"));
        depth++;
        try { return CallTarget(raw, owner, self, args, names, values); }
        finally { depth--; }
    }

    private static object? CallTarget(object? raw, PyClass owner, PyInstance self,
        object?[] args, string[] names, object?[] values)
    {
        object? target = raw;
        if (raw is IPyForeignObject or PyInstance { ForeignInstance: not null } or PyClass { ForeignClass: not null })
            throw new PyNotImplementedError("foreign __call__ descriptor binding is not supported");
        if (raw is PyProperty p)
        {
            if (p.Getter is null)
                throw new PyAttributeError($"property '__call__' of '{self.Class.Name}' object has no getter");
            target = PyObject.InvokeBound(p.Getter, owner, self, [], [], []);
        }
        else if (raw is IPyNativeDescriptor descriptor)
            target = descriptor.Bind(owner, self);
        else if (raw is PyInstance custom && custom.Class.TryLookup("__get__", out var origin, out var getter))
        {
            // 用户定义的普通 __get__ 绑定到描述符实例，不绑定到被调用的对象；
            // 不执行实例自己的同名字段，也不推测嵌套描述符/外部布局。
            if (!Owns(custom) || getter is not PyFunction)
                throw new PyNotImplementedError("unsupported __call__ descriptor getter layout");
            target = PyObject.InvokeBound(getter, origin, custom, [self, self.Class], [], []);
        }
        // 包括原已绑定回调、普通 builtin 和无 __get__ 的可调用对象：此处不得再前插 self。
        return PyOps.CallValue(target, args, names, values);
    }
}

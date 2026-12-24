// 默认跨模块菱形的单个名字装饰器：先取类体当前原始绑定，再查持有者模块/默认内建。
// 识别的是真实规范对象，不是名字；不调用、跳过或替换任何未知用户可调用对象。
using System;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>严格普通类体在签发的方法定义点读取规范描述符，返回已冻结的真实可调用对象。</summary>
    public static object CaptureLinkedDescriptor(object? item, string name) =>
        CaptureLinkedDescriptor(item, name, false);

    /// <summary>仅在已证明的标准库名字绑定点额外接受原生 cached_property 类型实物。</summary>
    public static object CaptureLinkedDescriptor(object? item, string name, bool allowCached)
    {
        if (item is not PyClass cls || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw PyModules.InvalidDescriptor();
        object? value = PyModules.ReadLinkedSourceName(cls, owner, name);
        if (ReferenceEquals(value, BuiltinFunction("property")) || ReferenceEquals(value, BuiltinFunction("classmethod"))
            || ReferenceEquals(value, BuiltinFunction("staticmethod"))
            || allowCached && ReferenceEquals(value, PyCachedProperty.Type)) return value!;
        throw PyModules.InvalidDescriptor();
    }

    /// <summary>普通类体外部名字的一次值捕获，不提前执行构造器，也不放行用户描述符。</summary>
    public static object? CaptureLinkedNamespaceValue(object? item, string name)
    {
        if (item is not PyClass cls || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw InvalidLinkedNamespaceValue();
        object? value = PyModules.ReadLinkedSourceName(cls, owner, name);
        return IsPlainLinkedValue(value) || IsExactLinkedContainer(value) ? value : throw InvalidLinkedNamespaceValue();
    }

    private static bool IsPlainLinkedValue(object? value)
    {
        if (value is null or PyNone or string or bool or long or double or System.Numerics.BigInteger) return true;
        string? original = value switch { PyType type => type.Name, PyBuiltinFunction fn => fn.Name, _ => null };
        return original is not null && LinkedPlainBuiltins.Canonical.TryGet(original, out var root)
            && ReferenceEquals(value, root);
    }

    // 仅普通类域的一次已认证值捕获：具体内建载体没有可改写的用户类或描述符协议。
    // 不读取元素、哈希或重建容器；tuple 的内部命名/URL 派生载体不能借普通 tuple 权限。
    private static bool IsExactLinkedContainer(object? value)
    {
        if (value is IPyForeignObject or PyInstance or PyNativeObject) return false;
        string? rootName = value switch
        {
            PyList => "list",
            PyDict => "dict",
            PyTuple tuple when tuple.GetType() == typeof(PyTuple) => "tuple",
            PySet => "set",
            PyFrozenSet => "frozenset",
            _ => null,
        };
        // 先证明不可替换的实际载体，再核私有规范对象；公开 builtins 的重绑不给身份。
        return rootName is not null && LinkedPlainBuiltins.Canonical.TryGet(rootName, out var root)
            && ReferenceEquals(PyObject.TypeOf(value), root);
    }

    // 仅首次查内建实物时建私有规范表；用户可以改当前 builtins，但不能往这张表里签发任意同名对象。
    private static class LinkedPlainBuiltins
    {
        internal static readonly PyDict Canonical = PyModuleBuiltins.Create();
    }

    private static PyNotImplementedError InvalidLinkedNamespaceValue() =>
        new("linked class source binding requires a plain native value in the current class body");
}

public sealed partial class PyClass
{
    internal bool OwnsPendingDescriptor(ModuleExecutionSource owner) =>
        _publication is { Linked: { } proof, Owner: { } actual, BindingKey: { } key }
        && proof.StartsWith("@live:", StringComparison.Ordinal) && key == Name
        && ReferenceEquals(owner, actual);
}

public static partial class PyModules
{
    internal static PyNotImplementedError InvalidDescriptor() =>
        new("linked method decorator requires a canonical native descriptor in the current class body");

    internal static object? ReadLinkedSourceName(PyClass cls, ModuleExecutionSource owner, string name)
    {
        if (name.Length == 0 || owner.Source is not { IsInstance: false } source
            || !cls.OwnsPendingDescriptor(owner)
            || owner.Builtins is not null && !ReferenceEquals(owner.Builtins, PyModuleBuiltins.Default))
            throw InvalidDescriptor();
        _ = CurrentLinked(source.InitialName, owner);
        if (!cls.Attributes.TryGetValue(name, out object? value))
        {
            // 当前类局部命名空间不继承父类；模块动态写与已声明槽均优先于内建。
            var module = Cache[source.InitialName];
            try { value = module.GetAttr(name); }
            catch (PyBaseException error) when (error is PyAttributeError or PyNameError)
            {
                // 若编译模块的类体会捕获另一 builtins 字典，不得借用默认注册对象补空。
                try
                {
                    var mapping = module.GetAttr("__builtins__");
                    if (!ReferenceEquals(mapping, PyModuleBuiltins.Default)) throw InvalidDescriptor();
                }
                catch (PyBaseException missing) when (missing is PyAttributeError or PyNameError) { }
                value = PyOps.LoadDefaultBuiltin(name);
            }
        }
        return value;
    }
}

// 默认普通闭图只读本次类体已经写入的规范property对象；不借继承/外层/内建名称回退。
using System;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>在真实setter装饰器求值点绑定当前原始property的规范原生访问器。</summary>
    public static object CaptureLinkedPropertySetter(object? item, string name)
    {
        if (item is not PyClass cls || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw PyModules.InvalidPropertySetter();
        return PyModules.ReadLinkedPropertySetter(cls, owner, name);
    }
}

public static partial class PyModules
{
    internal static PyNotImplementedError InvalidPropertySetter() =>
        new("linked property setter requires a previous canonical property in the current class namespace");

    internal static object ReadLinkedPropertySetter(PyClass cls, ModuleExecutionSource owner, string name)
    {
        if (name.Length == 0 || name.StartsWith("__", StringComparison.Ordinal)
            || owner.Source is not { IsInstance: false } source || !cls.OwnsPendingDescriptor(owner))
            throw InvalidPropertySetter();
        _ = CurrentLinked(source.InitialName, owner);
        if (!cls.Attributes.TryGetValue(name, out var raw) || raw is not PyProperty property
            || property.Getter is not PyFunction || property.Setter is not (null or PyFunction)
            || property.Deleter is not null)
            throw InvalidPropertySetter();
        // 规范sealed property创建真实固定接收者的原生方法；后续原CallValue恰好一次。
        if (property.GetAccessor("setter") is not PyBuiltinMethod bound
            || !ReferenceEquals(bound.GetMetadata("__self__"), property))
            throw InvalidPropertySetter();
        return bound;
    }
}

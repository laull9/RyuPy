// 只在已选的普通 def 真正创建后签发，按创建时模块执行与函数对象身份核对；公有名称不是凭据。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>已选普通顶层定义点的冷登记，仅对这次实际创建的原生 Python 函数有效。</summary>
    public static void PublishLinkedFunction(object? target, string name)
    {
        if (target is not PyFunction fn || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner
            || owner.Source is not { } source
            || !ReferenceEquals(PyFunctionDefinition.Source(fn.Signature), source))
            throw InvalidLinkedNamespaceValue();
        if (source.IsInstance)
        {
            PyModules.PublishInstancePlainDefinition(owner,source,name,fn);
            return;
        }
        PyModules.PublishPlainDefinition(owner, source.InitialName, name, fn);
    }

    /// <summary>按真实类作用域读取一次；普通函数另查其来自已提交的那次注册执行。</summary>
    public static object? CaptureLinkedFunctionValue(object? item, string name, string module, string declaration)
    {
        if (item is not PyClass cls || PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner)
            throw InvalidLinkedNamespaceValue();
        object? actual = PyModules.ReadLinkedSourceName(cls, owner, name);
        if (IsPlainLinkedValue(actual)) return actual;
        if (actual is PyFunction fn && PyModules.IsCommittedPlainDefinition(module, declaration, fn)) return fn;
        throw InvalidLinkedNamespaceValue();
    }
}

public static partial class PyModules
{
    internal static void PublishPlainDefinition(ModuleExecutionSource owner, string module, string name, PyFunction value)
    {
        var current = CurrentLinked(module, owner);
        current.Functions ??= new Dictionary<string, PyFunction>(StringComparer.Ordinal);
        if (!current.Functions.TryAdd(name, value))
            throw new PyNotImplementedError("duplicate ordinary function definition receipt");
    }

    internal static bool IsCommittedPlainDefinition(string expected, string declaration, PyFunction value)
    {
        if (PyProvider.Current is not null || !Cache.TryGetValue(expected, out var module)
            || module.State != 2 || module.Name != expected || module.IsNativeRegistration || module.ForeignObject is not null
            || !Registry.TryGetValue(expected, out var registration) || registration.NativeRegistration
            || !LinkedRegistry.Active.TryGetValue(module, out var current) || !ReferenceEquals(current.Registration, registration)) return false;
        if (registration.InstanceCode is not null)
            return IsCommittedInstancePlainDefinition(module,registration,current,expected,declaration,value);
        if (current.Owner.Source is not { IsInstance: false } source || !ReferenceEquals(source, PyFunctionDefinition.Source(value.Signature))
            || source.InitialName != expected || source.LegacyGetter != registration.Get) return false;
        return current.Functions is { } defs && defs.TryGetValue(declaration, out var signed) && ReferenceEquals(signed, value);
    }
}

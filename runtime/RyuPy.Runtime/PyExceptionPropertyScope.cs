// 本地用户异常的真实property冷协议。只消费已登记普通源码的实际编译accessor；
// 不改普通PyInstance/PIC、外来异常、缺accessor及原专用异常元数据守卫。
using System;

namespace RyuPy.Runtime;

internal static class PyExceptionPropertyScope
{
    internal static bool Allows(PyBaseException exception, string name)
    {
        // 保留现有专门字段/写删入口及其拒绝域；不让普通property替代异常内核元数据。
        if (exception.ForeignObject is not null || exception.PythonClass is not { } cls
            || exception is PySyntaxError or PyGetoptError or PyOptParseError
            || name.StartsWith("__", StringComparison.Ordinal)
            || PyExceptionNotes.IsName(name)
            || exception is PyImportError && name == "name")
            return false;
        return PyExceptionMatch.IsLocalExceptionClass(cls);
    }

    private static bool IsAccessor(object? accessor) =>
        accessor is PyFunction { UsesSuper: false } function
        && function.Body.Target is null
        && PyFunctionDefinition.IsOrdinarySourceDefinition(function.Signature);

    private static PyFunction RequireAccessor(object? accessor) =>
        IsAccessor(accessor) ? (PyFunction)accessor! : throw Unsupported();

    private static PyNotImplementedError Unsupported() =>
        new("native exception property requires a supplied local compiled accessor without custom attribute hooks");

    // 壳本身不是来源凭据；owner始终来自实际异常类链查找，self始终是原异常实例。
    internal static object? Read(PyBaseException exception, PyClass owner, PyProperty property)
    {
        var cls = exception.PythonClass!;
        if (cls.TryLookup("__getattribute__", out _, out _) || cls.TryLookup("__getattr__", out _, out _))
            throw Unsupported();
        return PyObject.InvokeBound(RequireAccessor(property.Getter), owner, exception, [], [], []);
    }

    private static bool TryProperty(PyBaseException exception, string name, out PyClass owner, out PyProperty property)
    {
        owner = null!;
        property = null!;
        if (exception.ForeignObject is not null || exception.PythonClass is not { } cls
            || !cls.HasProperties || !cls.TryLookup(name, out owner, out object? raw)
            || raw is not PyProperty actual || !Allows(exception, name))
            return false;
        property = actual;
        return true;
    }

    internal static bool TryWrite(PyBaseException exception, string name, object? value)
    {
        if (!TryProperty(exception, name, out var owner, out var property)) return false;
        if (exception.PythonClass!.TryLookup("__setattr__", out _, out _)) throw Unsupported();
        PyObject.InvokeBound(RequireAccessor(property.Setter), owner, exception, [value], [], []);
        return true;
    }

    internal static bool CanDelete(PyBaseException exception, string name, PyProperty property) =>
        Allows(exception, name) && IsAccessor(property.Deleter);

    // 原删除guard已经验证真实删除协议和自定义__delattr__；在当前真实查找后消费而非删同名字典项。
    internal static bool TryDelete(PyBaseException exception, string name)
    {
        if (!TryProperty(exception, name, out var owner, out var property)) return false;
        PyObject.InvokeBound(RequireAccessor(property.Deleter), owner, exception, [], [], []);
        return true;
    }
}

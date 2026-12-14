using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

// Disposable proof: a pair of distinct builtin warning siblings; at most one direct user subclass.
// Shared CLR Warning carrier; both sibling handler chains must use dynamic dispatch.
public sealed partial class PyClass
{
    private bool _warningDiamond;
    internal bool IsWarningDiamond => _warningDiamond && _miMroTuple is not null;
    private sealed class WarningValue(string name, object?[] args) : PyWarning(name, "", args);

    private static bool Leaf(string name) => name != "Warning" && PyExceptionHierarchy.IsSubclass(name, "Warning");

    private bool PrepareWarningDiamond(object?[] bases)
    {
        if (bases.Length != 2 || PyProvider.Current is not null) return false;
        if (bases is [PyType first, PyType second] && Leaf(first.Name) && Leaf(second.Name)
            && !ReferenceEquals(first, second)
            && ReferenceEquals(first, PyType.Get(first.Name)) && ReferenceEquals(second, PyType.Get(second.Name)))
        {
            BuiltinBase = first.Name;
            _warningDiamond = true;
            _pendingMiBases = (object?[])bases.Clone();
            return true;
        }
        var parent = bases[0] as PyClass ?? bases[1] as PyClass;
        var other = bases[1] as PyType ?? bases[0] as PyType;
        if (parent is not { BaseClass: null, BuiltinBase: { } root, ExceptionFactory: not null,
                HasForeignHierarchy: false, HasMultipleInheritance: false }
            || other is null || !ReferenceEquals(other, PyType.Get(other.Name))
            || !Leaf(root) || !Leaf(other.Name) || root == other.Name) return false;
        _warningDiamond = true;
        _pendingMiBases = (object?[])bases.Clone();
        BaseClass = parent;
        return true;
    }

    private static void CheckWarningNamespace(PyClass cls)
    {
        foreach (var pair in cls.Attributes)
            if (pair.Key is not ("__module__" or "__qualname__" or "__doc__") || pair.Value is not string)
                throw new PyNotImplementedError("unsupported warning diamond namespace");
    }

    private void ValidateWarningReady()
    {
        if (!IsWarningDiamond || _failedMi)
            throw new PyNotImplementedError("unpublished warning diamond");
        CheckWarningNamespace(this);
        if (BaseClass is not null) CheckWarningNamespace(BaseClass);
    }

    private void CompleteWarningDiamond(object?[] bases)
    {
        var parent = BaseClass;
        if (parent is not null) CheckWarningNamespace(parent);
        CheckWarningNamespace(this);
        var chain = new List<object?> { this };
        foreach (var value in bases)
        {
            chain.Add(value);
            if (parent is not null && ReferenceEquals(value, parent)) chain.Add(PyType.Get(parent.BuiltinBase!));
        }
        chain.Add(PyType.Get("Warning"));
        chain.Add(PyType.Get("Exception"));
        chain.Add(PyType.Get("BaseException"));
        chain.Add(PyBaseObject.Type);
        _ordinaryMro = parent is null ? [this] : [this, parent];
        _miBasesTuple = new PyTuple((object?[])bases.Clone());
        _miMroTuple = new PyTuple(chain.ToArray());
        _pendingMiBases = null;
        ExceptionFactory = static (cls, args) => new WarningValue(cls.Name, args);
    }

    private bool HasWarningBuiltin(string name)
    {
        foreach (object? value in _miMroTuple!.Items)
            if (value is PyType type && type.Name == name) return true;
        return false;
    }
}

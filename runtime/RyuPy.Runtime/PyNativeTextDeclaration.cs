// 声明与实例布局分开。真实 TextIOWrapper 单基类及其后代可以存在和反射；无认证实例时绝不分配PyInstance。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal static class PyNativeTextDeclaration
{
    private sealed class Shape(object parent, PyTuple inherited, PyClass owner)
    {
        internal readonly object Parent = parent;
        internal readonly PyTuple Bases = new([parent]);
        internal readonly PyTuple Mro = Extend(inherited, owner);
        internal bool Ready;
    }

    private static readonly ConditionalWeakTable<PyClass, Shape> Shapes = new();
    private static bool NativeDomain => PyProvider.Current is null && PyForeignClassBridge.Current is null;
    internal static bool IsDeclaration(PyClass cls) => cls.IsNativeRuntimeClass && Shapes.TryGetValue(cls, out _);
    internal static bool IsPreparedBase(object? value) => NativeDomain
        && (ReferenceEquals(value, PyNativeIoHierarchy.Wrapper) || value is PyClass cls && IsDeclaration(cls) && Ready(cls).Ready);

    private static PyTuple Extend(PyTuple inherited, PyClass owner)
    {
        var nodes = new object?[inherited.Items.Length + 1];
        nodes[0] = owner;
        inherited.Items.CopyTo(nodes, 1);
        return new PyTuple(nodes);
    }

    private static Shape Ready(PyClass cls)
    {
        if (!NativeDomain || !Shapes.TryGetValue(cls, out var shape) || !shape.Ready)
            throw Refuse("unpublished or external declaration");
        return shape;
    }

    internal static void Prepare(PyClass cls, object parent)
    {
        if (!IsPreparedBase(parent)) throw Refuse("unverified native base");
        var inherited = parent is PyClass ancestor ? Ready(ancestor).Mro
            : (PyTuple)PyNativeIoHierarchy.Wrapper.GetAttr("__mro__")!;
        cls.BaseClass = parent as PyClass;
        cls.IsNativeRuntimeClass = true;
        Shapes.Add(cls, new(parent, inherited, cls));
    }

    // 仅支持不会触发尚未实现的class creation回调的实值；允许用户__del__的函数对象，绝不调用析构。
    private static void CheckMember(string name, object? member)
    {
        if (name is "__slots__" or "__base__" or "__bases__" or "__mro__" or "__dict__" or "__weakref__" or "__name__" or "__class__"
            or "__init_subclass__" or "__class_getitem__" or "__mro_entries__" or "__set_name__")
            throw Refuse("class layout or callback: " + name);
        if (member is not (null or PyNone or bool or int or long or double or string or PyType or PyTuple or PyList or PyDict
                or PyFunction or PyStaticMethod { Value: PyFunction } or PyClassMethod { Value: PyFunction }))
            throw Refuse("unverified class descriptor: " + name);
    }

    internal static void Finish(PyClass cls)
    {
        if (!NativeDomain || !Shapes.TryGetValue(cls, out var shape) || shape.Ready || cls.HasMultipleInheritance
            || cls.HasForeignHierarchy || cls.BuiltinBase is not null || cls.ExceptionFactory is not null
            || cls.HasEnumMetadata || cls.DataclassActive || cls.HasStringLayout || cls.HasListLayout || cls.HasDictLayout)
            throw Refuse("invalid declaration layout");
        // 校验最终命名空间，失败时编译器不公开新class；不提前执行、也不静默忽略descriptor回调。
        foreach (var pair in cls.Attributes) CheckMember(pair.Key, pair.Value);
        if (cls.Attributes.TryGetValue("__new__", out var allocator) && allocator is PyFunction function)
            cls.SetAttr("__new__", new PyStaticMethod(function));
        if (cls.Attributes.ContainsKey("__eq__") && !cls.Attributes.ContainsKey("__hash__"))
            cls.SetAttr("__hash__", PyNone.Instance);
        shape.Ready = true;
    }

    internal static void GuardMutation(PyClass cls, string name, object? value)
    {
        if (Shapes.TryGetValue(cls, out var shape) && shape.Ready) CheckMember(name, value);
    }

    internal static object Base(PyClass cls) => Ready(cls).Parent;
    internal static PyTuple Bases(PyClass cls) => Ready(cls).Bases;
    internal static PyTuple Mro(PyClass cls) => Ready(cls).Mro;
    internal static bool IsSubclass(PyClass cls, PyNativeType target)
    {
        _ = Ready(cls);
        return PyNativeIoHierarchy.Wrapper.IsSubclassOf(target);
    }

    internal static bool TryInherited(PyClass cls, string name, out object? value)
    {
        _ = Ready(cls);
        if (name == "mro")
        {
            value = new PyBuiltinMethod(cls, name, static (receiver, _, args, names, _) =>
            {
                if (args.Length != 0 || names.Length != 0) throw new PyTypeError("mro() takes no arguments");
                return new PyList(Mro((PyClass)receiver).Items);
            });
            return true;
        }
        if (PyNativeIoHierarchy.IsWrapperDescriptor(name)) throw Refuse("native root descriptor: " + name);
        value = null;
        return false;
    }

    internal static void RefuseAllocation(PyClass cls)
    {
        if (IsDeclaration(cls)) throw Refuse("instance allocation");
    }

    internal static PyNotImplementedError Refuse(string operation) => (PyNotImplementedError)PyErrors.PrepareRaise(
        new PyNotImplementedError("native TextIOWrapper declaration only: " + operation));
}

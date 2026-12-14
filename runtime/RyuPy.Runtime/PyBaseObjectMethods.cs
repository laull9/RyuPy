// 裸 object 的有限槽方法；派生分配属于后续构造协议，不能静默创建假实例。
using System;
using System.Collections.Concurrent;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal static class PyBaseObjectMethods
{
    private static readonly ConcurrentDictionary<string, Method> Methods = new();
    internal static bool IsMethod(string name) => name is "__new__" or "__init__"
        or "__eq__" or "__ne__" or "__repr__" or "__str__" or "__hash__"
        or "__setattr__" or "__delattr__";
    // list继承的object.__str__与object根共享同一描述符；repr用户回调不进入旧广catch。
    internal static object Unbound(string name) => name == "__str__" ? PyListDescriptors.Unbound(name)
        : Methods.GetOrAdd(name, static n => new Method(n, null));
    internal static object Bind(PyBaseObject value, string name) => new Method(name, value);
    internal static object BindConstruction(object value, string name) => new Method(name, value);
    internal static object? BoundEqualityOwner(object? value) =>
        value is Method method ? method.EqualityOwner : null;
    internal static bool IsRootNew(object? value) => ReferenceEquals(value, Unbound("__new__"));
    internal static bool IsRootInit(object? value) => ReferenceEquals(value, Unbound("__init__"));
    internal static bool IsRootHash(object? value) =>
        value is Method && ReferenceEquals(value, Unbound("__hash__"));

    // A class may also explicitly store the exact object.__eq__ wrapper.
    // Do not treat an arbitrary callable or an already bound method as a descriptor.
    internal static object? BindRootHash(object? value, object? self)
    {
        if (self is null || value is not Method) return value;
        if (IsRootHash(value)) return BindConstruction(self, "__hash__");
        return self is PyInstance instance && instance.Class.SupportsOrdinaryEqualityValue
            && ReferenceEquals(value, Unbound("__eq__")) ? BindConstruction(self, "__eq__") : value;
    }

    // 独立原生可调用槽，不冒 PyFunction，也不走普通方法 PIC 的可变实例字典。
    private sealed class Method(string name, object? receiver) : PyNativeObject, IPyNativeCallable
    {
        // No new per-wrapper field or interning. Unbound and non-ordinary owners stay opaque.
        internal object? EqualityOwner => name == "__eq__" && receiver is PyInstance { ForeignInstance: null } i
            && i.Class.SupportsOrdinaryEqualityValue ? i : null;
        public override string TypeName => receiver is not null ? "method-wrapper"
            : name == "__new__" ? "builtin_function_or_method" : "wrapper_descriptor";
        public override object? GetAttr(string attribute) => attribute switch
        {
            "__name__" => name,
            "__qualname__" => "object." + name,
            "__objclass__" when name != "__new__" => PyBaseObject.Type,
            "__self__" when receiver is not null => receiver,
            "__class__" => PyType.Get(TypeName),
            _ => throw Missing(attribute),
        };
        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            try { return InvokeCore(args, names, values); }
            catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
        }
        private object? InvokeCore(object?[] args, string[] names, object?[] values)
        {
            if (name == "__new__") return New(args, names, values);
            int offset = receiver is null ? 1 : 0;
            if (args.Length < offset)
                throw new PyTypeError($"descriptor '{name}' of 'object' object needs an argument");
            object? self = receiver ?? args[0];
            PyLexicalClassGuard.Receiver(self);
            int extra = args.Length - offset;
            if (self is PyThreadLocal && name is "__setattr__" or "__delattr__")
                throw new PyTypeError($"can't apply this {name} to _thread._local object");
            if (name == "__init__")
            {
                if (self is PyInstance { ForeignInstance: { } foreignInit })
                {
                    PyForeignClassBridge.Require().InitializeFromBaseObject(foreignInit, args[offset..], names, values);
                    return PyNone.Instance;
                }
                // str沿真正object根init身份；仅其实际布局走专用参数规则，普通对象原路不变。
                if (PyStringLayout.TryGet(self, out _))
                    return PyStringLayout.Init(self, offset == 0 ? args : args[1..], names, []);
                if (extra == 0 && names.Length == 0) return PyNone.Instance;
                if (self is PyInstance instance)
                {
                    instance.Class.CheckRootInitArguments(extra, names.Length);
                    return PyNone.Instance;
                }
                throw new PyTypeError("object.__init__() takes exactly one argument (the instance to initialize)");
            }
            if (name == "__setattr__")
            {
                if (extra != 2 || names.Length != 0)
                    throw new PyTypeError($"object.__setattr__() takes exactly 2 arguments ({extra + 1} given with self)");
                if (args[offset] is not string attrName)
                    throw new PyTypeError("attribute name must be string");
                if (self is PyInstance { ForeignInstance: { } foreignSet })
                    PyForeignClassBridge.Require().SetAttrFromBaseObject(foreignSet, attrName, args[offset + 1]);
                else if (self is PyInstance instance)
                    PyObject.InitializeDataclassField(instance, attrName, args[offset + 1]);
                else
                    PyObject.SetAttr(self, attrName, args[offset + 1]);
                return PyNone.Instance;
            }
            if (name == "__delattr__")
            {
                if (extra != 1 || names.Length != 0)
                    throw new PyTypeError($"object.__delattr__() takes exactly 1 argument ({extra + 1} given with self)");
                if (args[offset] is not string attrName)
                    throw new PyTypeError("attribute name must be string");
                PyObject.DeleteObjectAttribute(self, attrName, true);
                return PyNone.Instance;
            }
            if (name == "__eq__")
            {
                if (names.Length != 0) throw new PyTypeError("wrapper __eq__() takes no keyword arguments");
                if (extra != 1) throw new PyTypeError($"expected 1 argument, got {extra}");
                return ReferenceEquals(self, args[offset]) ? true : PyNotImplemented.Instance;
            }
            int required = name == "__ne__" ? 1 : 0;
            if (extra != required || names.Length != 0)
                throw new PyTypeError($"object.{name}() requires {required + 1} positional arguments");
            if (name == "__ne__")
            {
                // 直接 object.__ne__ 仍尊重 self 的真实 __eq__，NI 不得提前变 True。
                if (PyObject.TryMethod1(self, "__eq__", args[offset], out object? equal))
                    return equal is PyNotImplemented ? equal : !PyOps.Truthy(equal);
                return ReferenceEquals(self, args[offset]) ? false : PyNotImplemented.Instance;
            }
            if (name == "__hash__") return (long)RuntimeHelpers.GetHashCode(self ?? PyNone.Instance);
            if (self is not PyBaseObject bare)
                throw new PyNotImplementedError("explicit object repr/str for derived or other builtins is not supported yet");
            return bare.PythonRepr();
        }
        private static object? New(object?[] args, string[] names, object?[] values)
        {
            if (args.Length == 0) throw new PyTypeError("object.__new__(): not enough arguments");
            object? cls = args[0];
            if (cls is PyClass userClass)
                return userClass.AllocateFromObject(args.Length - 1, names.Length, args, names, values);
            if (cls is IPyForeignObject foreignClass && PyForeignClassBridge.IsType(foreignClass))
                return PyForeignClassBridge.Require().AllocateFromBaseObject(foreignClass, args[1..], names, values);
            if (!ReferenceEquals(cls, PyBaseObject.Type))
            {
                if (cls is PyType or PyNativeType)
                    throw new PyTypeError("object.__new__ cannot allocate this builtin layout");
                throw new PyTypeError($"object.__new__(X): X is not a type object ({PyRepr.TypeName(cls)})");
            }
            if (args.Length != 1 || names.Length != 0) throw new PyTypeError("object() takes no arguments");
            return PyBaseObject.Create([], []);
        }
    }
}

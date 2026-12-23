// 普通已证函数的冷 __get__ wrapper；复用实际显式方法构造，不伪造词法 owner、不改变隐式绑定或 PIC。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal sealed class PyFunctionGetDescriptor(PyFunction function) : PyNativeObject, IPyNativeCallable
{
    public override string TypeName => "method-wrapper";
    private readonly PyFunction _function = function;

    public override object? GetAttr(string name) => name switch
    {
        "__self__" => _function,
        "__name__" => "__get__",
        "__qualname__" => "function.__get__",
        "__objclass__" => PyType.Get("function"),
        "__class__" => PyType.Get(TypeName),
        "__doc__" => "Return an attribute of instance, which is of type owner.",
        "__text_signature__" => "($self, instance, owner=None, /)",
        "__eq__" or "__ne__" or "__hash__" => new Member(this, name),
        _ => throw Missing(name),
    };

    public object? Invoke(object?[] args, string[] names, object?[] values)
    {
        try
        {
            if (names.Length != 0) throw new PyTypeError("wrapper __get__() takes no keyword arguments");
            if (args.Length < 1) throw new PyTypeError($" expected at least 1 argument, got {args.Length}");
            if (args.Length > 2) throw new PyTypeError($" expected at most 2 arguments, got {args.Length}");
            if (args[0] is null or PyNone)
            {
                // owner 只在没有实例时决定返回原函数；不读其属性，也不将其误作词法声明类。
                if (args.Length == 1 || args[1] is null or PyNone)
                    throw new PyTypeError("__get__(None, None) is invalid");
                return _function;
            }
            if (_function.UsesSuper)
                throw new PyNotImplementedError("function descriptor binding with lexical super is not supported");
            return PyExplicitMethod.Construct([_function, args[0]], []);
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    private static PyBaseException Mutation(string name, object? value, bool deleting) => name switch
    {
        "__self__" => new PyAttributeError("readonly attribute"),
        "__name__" or "__qualname__" or "__doc__" or "__text_signature__" or "__objclass__"
            => new PyAttributeError($"attribute '{name}' of 'method-wrapper' objects is not writable"),
        "__eq__" or "__ne__" or "__hash__" => new PyAttributeError($"'method-wrapper' object attribute '{name}' is read-only"),
        "__class__" when deleting => new PyTypeError("can't delete __class__ attribute"),
        "__class__" when value is IPyForeignObject or PyClass { ForeignClass: not null }
            => new PyNotImplementedError("foreign method-wrapper class assignment is not supported"),
        "__class__" => new PyTypeError(value is PyType or PyClass or PyNativeType or PyTypedDictType
            ? "__class__ assignment only supported for mutable types or ModuleType subclasses"
            : $"__class__ must be set to a class, not '{PyRepr.TypeName(value)}' object"),
        _ => new PyAttributeError($"'method-wrapper' object has no attribute '{name}'"),
    };

    public override void SetAttr(string name, object? value) => throw Mutation(name, value, false);
    public override void DelAttr(string name) => throw Mutation(name, null, true);

    public override string PythonRepr() =>
        $"<method-wrapper '__get__' of function object at 0x{RuntimeHelpers.GetHashCode(_function):x}>";

    // 新读取生成独立 wrapper，比较及 hash 仍用同一个真实函数与描述符的身份，不消费可改元数据。
    private sealed class Member(PyFunctionGetDescriptor receiver, string name) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "method-wrapper";
        public override object? GetAttr(string attribute) => attribute switch
        {
            "__self__" => receiver,
            "__name__" => name,
            "__qualname__" => "method-wrapper." + name,
            "__objclass__" or "__class__" => PyType.Get(TypeName),
            _ => throw Missing(attribute),
        };

        public override void SetAttr(string attribute, object? value) => throw Mutation(attribute, value, false);
        public override void DelAttr(string attribute) => throw Mutation(attribute, null, true);

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            if (names.Length != 0) throw new PyTypeError($"wrapper {name}() takes no keyword arguments");
            int required = name == "__hash__" ? 0 : 1;
            if (args.Length != required) throw new PyTypeError($" expected {required} arguments, got {args.Length}");
            if (name == "__hash__")
            {
                long hash = HashCode.Combine(RuntimeHelpers.GetHashCode(receiver._function), "__get__");
                return PyInt.Box(hash == -1 ? -2 : hash);
            }
            if (args[0] is not PyFunctionGetDescriptor other) return PyNotImplemented.Instance;
            bool same = ReferenceEquals(receiver._function, other._function);
            return PyOps.BoxBool(name == "__ne__" ? !same : same);
        }
    }
}

// operator.attrgetter 只预分割路径；每次调用重新读取原接收者，既不缓存描述符值也不合并重复路径。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class PyAttrGetter : PyNativeObject, IPyNativeCallable
{
    internal static readonly PyNativeType Type = CreateType();
    private readonly string[] names;
    private readonly string[][] paths;

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("attrgetter", "operator", Create, value => value is PyAttrGetter);
        type.SetAttr("__class__", PyType.Get("type"));
        type.SetAttr("__base__", PyBaseObject.Type);
        type.SetAttr("__bases__", new PyTuple([PyBaseObject.Type]));
        type.SetAttr("__mro__", new PyTuple([type, PyBaseObject.Type]));
        type.SetAttr("__call__", new CallSlot(null));
        return type;
    }

    private PyAttrGetter(string[] names, string[][] paths)
    { this.names = names; this.paths = paths; }

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);
    private static void Check(int count, string[] keywords, bool creating)
    {
        if (keywords.Length != 0)
            throw Own(new PyTypeError("attrgetter() takes no keyword arguments"));
        if (creating ? count == 0 : count != 1)
            throw Own(new PyTypeError($"attrgetter expected 1 argument, got {count}"));
    }

    private static object Create(object?[] args, string[] keywords, object?[] values)
    {
        Check(args.Length, keywords, true);
        var names = new string[args.Length];
        var paths = new string[args.Length][];
        for (int i = 0; i < args.Length; i++)
        {
            // 非点路径的 str 子类可作为原对象传入 __getattr__，当前 string ABI 不可冒充此身份。
            if (args[i] is PyStringInstance or IPyForeignObject)
                throw Own(new PyNotImplementedError("operator.attrgetter requires native exact string paths"));
            if (args[i] is not string name)
                throw Own(new PyTypeError("attribute name must be a string"));
            names[i] = name;
            paths[i] = Split(name);
        }
        return new PyAttrGetter(names, paths);
    }

    private static string[] Split(string name)
    {
        // 包括前后和连续空字段。使用码点旁表感知的切片，不折叠相邻的独立代理码点。
        int dot = name.IndexOf('.');
        if (dot < 0) return [name];
        var parts = new List<string>();
        int start = 0;
        while (dot >= 0)
        {
            parts.Add(PyUnicodePoints.Substring(name, start, dot - start));
            start = dot + 1;
            dot = name.IndexOf('.', start);
        }
        parts.Add(PyUnicodePoints.Substring(name, start, name.Length - start));
        return parts.ToArray();
    }

    public override string TypeName => "operator.attrgetter";
    public override string PythonRepr() =>
        $"operator.attrgetter({string.Join(", ", Array.ConvertAll(names, static name => PyRepr.Repr(name)))})";

    public override object GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__module__" => "operator",
        "__call__" => new CallSlot(this),
        _ => throw Own(Missing(name)),
    };

    public object? Invoke(object?[] args, string[] keywords, object?[] values)
    {
        Check(args.Length, keywords, false);
        if (paths.Length == 1) return Follow(args[0], paths[0]);
        var results = new object?[paths.Length];
        for (int i = 0; i < paths.Length; i++)
            results[i] = Follow(args[0], paths[i]);
        return new PyTuple(results);
    }

    private static object Follow(object? receiver, string[] parts)
    {
        foreach (string part in parts)
            receiver = Read(receiver, part) ?? PyNone.Instance;
        return receiver!;
    }

    private static object? Read(object? receiver, string name)
    {
        if (receiver is PyClass { ForeignClass: null } cls)
        {
            // 类元数据和已知原生描述符交由统一查找；不把返回的任意实例误当描述符。
            object? value = PyObject.GetAttr(cls, name);
            if (value is PyInstance && cls.TryLookup(name, out _, out object? original)
                && ReferenceEquals(original, value) && Descriptor(value, out var slot))
                return Get(slot, PyNone.Instance, cls);
            return value;
        }
        if (receiver is not PyInstance { ForeignInstance: null } instance)
            return PyObject.GetAttr(receiver, name);
        var actual = instance.Class;
        actual.RequireLexicalFactoryReady();
        if (actual.TryLookup("__getattribute__", out _, out _))
            throw Own(new PyNotImplementedError("operator.attrgetter does not support custom __getattribute__"));
        if (!actual.TryLookup(name, out _, out object? raw))
            return PyObject.GetAttr(instance, name);

        // 数据描述符先于已有实例值；非数据描述符可被字段遮蔽。仅在真正消费描述符时
        // 进入特殊方法，不能先经过普通查找再重试用户 getter。
        bool custom = Descriptor(raw, out var descriptor);
        if (custom)
        {
            bool data = descriptor.Instance.Class.TryLookup("__set__", out _, out _)
                || descriptor.Instance.Class.TryLookup("__delete__", out _, out _);
            if (!data && instance.TryOwnAttribute(name, out _)) return PyObject.GetAttr(instance, name);
            PyTypingGenericProtocols.GuardDescriptorRead(actual, raw);
        }
        else if (raw is not PyProperty) return PyObject.GetAttr(instance, name);
        try
        {
            return custom ? Get(descriptor, instance, actual) : PyObject.GetAttr(instance, name);
        }
        catch (PyAttributeError)
        {
            // 常规缺属性时统一读取已调用 __getattr__，这里只处理 getter 自身抛出的缺属性。
            if (PyObject.TryMethod(instance, "__getattr__", [name], out object? fallback))
                return fallback;
            throw;
        }
    }

    private readonly record struct Getter(PyInstance Instance, PyClass Owner, object? Method);

    private static bool Descriptor(object? value, out Getter result)
    {
        if (value is PyInstance { ForeignInstance: null } instance
            && instance.Class.TryLookup("__get__", out PyClass owner, out object? method))
        {
            result = new Getter(instance, owner, method);
            return true;
        }
        result = default;
        return false;
    }

    private static object? Get(Getter slot, object receiver, PyClass type)
    {
        slot.Instance.Class.GuardInheritedGenericProtocol("__get__");
        if (slot.Method is not PyFunction)
            throw Own(new PyNotImplementedError("operator.attrgetter requires a function for a custom __get__"));
        return PyObject.InvokeBound(slot.Method, slot.Owner, slot.Instance, [receiver, type], [], []);
    }

    // 实例显式 __call__ 与类上的槽共用正文；getter 自身放入用户类时不绑定 self。
    private sealed class CallSlot(PyAttrGetter? owner) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => owner is null ? "wrapper_descriptor" : "method-wrapper";
        public override object GetAttr(string name) => name switch
        {
            "__class__" => PyType.Get(TypeName),
            "__name__" => "__call__",
            "__qualname__" => "attrgetter.__call__",
            "__objclass__" => Type,
            "__self__" when owner is not null => owner,
            _ => throw Own(Missing(name)),
        };

        public object? Invoke(object?[] args, string[] keywords, object?[] values)
        {
            if (owner is not null) return owner.Invoke(args, keywords, values);
            if (args.Length == 0)
                throw Own(new PyTypeError("descriptor '__call__' of 'operator.attrgetter' object needs an argument"));
            if (args[0] is not PyAttrGetter getter)
                throw Own(new PyTypeError($"descriptor '__call__' requires a 'operator.attrgetter' object but received a '{PyRepr.TypeName(args[0])}'"));
            return getter.Invoke(args[1..], keywords, values);
        }
    }
}

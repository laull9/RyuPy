// operator.itemgetter preserves the original keys and the ordinary subscription contract.
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class PyItemGetter : PyNativeObject, IPyNativeCallable
{
    internal static readonly PyNativeType Type = CreateType();
    private readonly object?[] keys;
    [ThreadStatic] private static HashSet<PyItemGetter>? reprActive;

    private PyItemGetter(object?[] keys) => this.keys = keys;

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("itemgetter", "operator", Create, value => value is PyItemGetter);
        type.SetAttr("__class__", PyType.Get("type"));
        type.SetAttr("__base__", PyBaseObject.Type);
        type.SetAttr("__bases__", new PyTuple([PyBaseObject.Type]));
        type.SetAttr("__mro__", new PyTuple([type, PyBaseObject.Type]));
        type.SetAttr("__call__", new CallSlot(null));
        type.SetAttr("__reduce__", new ReduceSlot(null));
        return type;
    }

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);

    private static void Check(int count, string[] keywords, bool creating)
    {
        if (keywords.Length != 0)
            throw Own(new PyTypeError("itemgetter() takes no keyword arguments"));
        if (creating ? count == 0 : count != 1)
            throw Own(new PyTypeError($"itemgetter expected 1 argument, got {count}"));
    }

    private static void RequireNative(object? value)
    {
        if (value is IPyForeignObject or PyInstance { ForeignInstance: not null } or PyClass { ForeignClass: not null })
            throw Own(new PyNotImplementedError("operator.itemgetter requires native receiver and keys"));
    }

    private static object Create(object?[] args, string[] keywords, object?[] values)
    {
        Check(args.Length, keywords, true);
        foreach (object? key in args) RequireNative(key);
        return new PyItemGetter((object?[])args.Clone());
    }

    public override string TypeName => "operator.itemgetter";

    public override string PythonRepr()
    {
        // A mutable item may later contain this getter, so the recursion guard is per call/thread.
        var active = reprActive ??= new HashSet<PyItemGetter>();
        if (!active.Add(this)) return "operator.itemgetter(...)";
        try
        {
            return $"operator.itemgetter({string.Join(", ", Array.ConvertAll(keys, static key => PyRepr.Repr(key)))})";
        }
        finally { active.Remove(this); }
    }

    public override object GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__module__" => "operator",
        "__call__" => new CallSlot(this),
        "__reduce__" => new ReduceSlot(this),
        _ => throw Own(Missing(name)),
    };

    public object? Invoke(object?[] args, string[] keywords, object?[] values)
    {
        Check(args.Length, keywords, false);
        object? receiver = args[0];
        RequireNative(receiver);
        if (keys.Length == 1) return PyOps.GetItem(receiver, keys[0]);
        var results = new object?[keys.Length];
        for (int i = 0; i < keys.Length; i++)
            results[i] = PyOps.GetItem(receiver, keys[i]);
        return new PyTuple(results);
    }

    private PyTuple Reduce() => new([Type, new PyTuple((object?[])keys.Clone())]);

    private sealed class CallSlot(PyItemGetter? owner) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => owner is null ? "wrapper_descriptor" : "method-wrapper";
        public override object GetAttr(string name) => name switch
        {
            "__class__" => PyType.Get(TypeName),
            "__name__" => "__call__",
            "__qualname__" => "itemgetter.__call__",
            "__objclass__" => Type,
            "__self__" when owner is not null => owner,
            _ => throw Own(Missing(name)),
        };

        public object? Invoke(object?[] args, string[] keywords, object?[] values)
        {
            if (owner is not null) return owner.Invoke(args, keywords, values);
            if (args.Length == 0)
                throw Own(new PyTypeError("descriptor '__call__' of 'operator.itemgetter' object needs an argument"));
            if (args[0] is not PyItemGetter getter)
                throw Own(new PyTypeError($"descriptor '__call__' requires a 'operator.itemgetter' object but received a '{PyRepr.TypeName(args[0])}'"));
            return getter.Invoke(args[1..], keywords, values);
        }
    }

    // This descriptor is specific to the native itemgetter type; it does not change generic binding.
    private sealed class ReduceSlot(PyItemGetter? owner) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => owner is null ? "method_descriptor" : "builtin_function_or_method";
        public override object GetAttr(string name) => name switch
        {
            "__class__" => PyType.Get(TypeName),
            "__name__" => "__reduce__",
            "__qualname__" => "itemgetter.__reduce__",
            "__objclass__" when owner is null => Type,
            "__self__" when owner is not null => owner,
            _ => throw Own(Missing(name)),
        };

        public object? Invoke(object?[] args, string[] keywords, object?[] values)
        {
            if (owner is null)
            {
                if (args.Length == 0)
                    throw Own(new PyTypeError("unbound method itemgetter.__reduce__() needs an argument"));
                if (args[0] is not PyItemGetter getter)
                    throw Own(new PyTypeError($"descriptor '__reduce__' requires a 'operator.itemgetter' object but received a '{PyRepr.TypeName(args[0])}'"));
                return new ReduceSlot(getter).Invoke(args[1..], keywords, values);
            }
            if (keywords.Length != 0)
                throw Own(new PyTypeError("itemgetter.__reduce__() takes no keyword arguments"));
            if (args.Length != 0)
                throw Own(new PyTypeError("itemgetter.__reduce__() takes no arguments"));
            return owner.Reduce();
        }
    }
}

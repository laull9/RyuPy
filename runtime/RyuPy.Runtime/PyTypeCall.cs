// type(x) 和 type(name, bases, namespace) 的公共绑定。多参绝不能退化成查询首参。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal static class PyTypeCall
{
    internal static object Invoke(object?[] args, string[] keywords)
    {
        if (keywords.Length > 1)
        {
            var seen = new HashSet<string>(StringComparer.Ordinal);
            foreach (string keyword in keywords)
                if (!seen.Add(keyword))
                    throw new PyTypeError($"type() got multiple values for keyword argument '{keyword}'");
        }
        if (args.Length == 1)
        {
            if (keywords.Length != 0) throw new PyTypeError("type() takes no keyword arguments");
            return PyObject.TypeOf(args[0]);
        }
        if (args.Length != 3) throw new PyTypeError("type() takes 1 or 3 arguments");
        if (args[0] is PyStringInstance) throw Unsupported();
        if (args[0] is not string) throw Argument(1, "str", args[0]);
        if (args[1] is not PyTuple) throw Argument(2, "tuple", args[1]);
        if (args[2] is PyDictInstance or PyOrderedDict) throw Unsupported();
        if (args[2] is not PyDict) throw Argument(3, "dict", args[2]);
        throw Unsupported();
    }

    private static PyTypeError Argument(int index, string expected, object? value) =>
        new($"type.__new__() argument {index} must be {expected}, not {PyRepr.TypeName(value)}");

    private static PyNotImplementedError Unsupported() =>
        new("unsupported dynamic type construction");
}

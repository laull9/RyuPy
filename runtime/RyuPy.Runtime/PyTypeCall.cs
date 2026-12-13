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
        if (args[0] is not string name) throw Argument(1, "str", args[0]);
        if (args[1] is not PyTuple bases) throw Argument(2, "tuple", args[1]);
        if (args[2] is PyDictInstance or PyOrderedDict) throw Unsupported();
        if (args[2] is not PyDict attributes) throw Argument(3, "dict", args[2]);
        if (bases.GetType() != typeof(PyTuple) || bases.Length > 1) throw Unsupported();
        // 不向动态类型提供未验证的元类、特殊布局、描述符或类创建回调。
        PyClass? parent = null;
        PyDataclassTemplate? template = null;
        if (bases.Items is [null or PyNone or bool or int or long or string or double])
            throw new PyTypeError("metaclass conflict: the metaclass of a derived class must be a (non-strict) subclass of the metaclasses of all its bases");
        if (bases.Items is [PyClass { Template: { } witness } root])
        {
            template = witness.DynamicChild(root, attributes, keywords);
            parent = root;
        }
        else if (bases.Length == 1 && !ReferenceEquals(bases.Items[0], PyBaseObject.Type))
        {
            if (bases.Items[0] is not PyClass { IsCompletedOrdinaryLexicalBase: true,
                HasMultipleInheritance: false, HasForeignHierarchy: false, IsLexicalFactoryFamily: false } cls)
                throw Unsupported();
            PyLexicalClassFactory.ValidateFamily(cls, allowSetter: false);
            foreach (PyClass ancestor in cls.MroClasses())
                if (ancestor.Attributes.ContainsKey("__new__") || ancestor.Attributes.ContainsKey("__init__")
                    || ancestor.Attributes.ContainsKey("__getattr__") || ancestor.Attributes.ContainsKey("__dict__"))
                    throw Unsupported();
            parent = cls;
        }
        if (name.Contains('\0')) throw new PyValueError("type name must not contain null characters");
        var result = new PyClass(name) { BaseClass = parent, MaterializeTypeDictionary = template is null, Template = template };
        // 只读最内层真实执行环境，不能借外层模块、函数可改 __module__ 或文件路径。
        if (!attributes.Contains("__module__"))
        {
            var caller = PyTraceback.CallerSource(1);
            if (!caller.Known || caller.OutOfStack || !caller.TryReadName(out object? module) || module is PyUnbound)
                throw Unsupported();
            result.Attributes["__module__"] = module ?? PyNone.Instance;
        }
        result.Attributes["__doc__"] = PyNone.Instance;
        foreach (var (key, value) in attributes.Entries())
        {
            if (key is not string field || !Allowed(field, value)) throw Unsupported();
            result.Attributes[field] = value;
        }
        // 先按普通类协议完成元数据和字典布局，根 __init_subclass__ 不接收关键字。
        PyOps.FinalizeOrdinaryClass(result);
        if (template is not null) PyModuleInstances.ClassCellGuard(result);
        if (keywords.Length != 0)
            throw new PyTypeError($"{PyObject.GetAttr(result, "__qualname__")}.__init_subclass__() takes no keyword arguments");
        return result;
    }

    private static bool Allowed(string name, object? value)
    {
        if (name.StartsWith("__", StringComparison.Ordinal)
            && name is not ("__doc__" or "__module__" or "__qualname__" or "__annotations__"))
            return false;
        return value is not (IPyNativeDescriptor or PyInstance or PyBaseException or PyNamedTupleInstance
            or PyProperty or PyStaticMethod or PyClassMethod or IPyForeignObject);
    }

    private static PyTypeError Argument(int index, string expected, object? value) =>
        new($"type.__new__() argument {index} must be {expected}, not {PyRepr.TypeName(value)}");

    private static PyNotImplementedError Unsupported() =>
        new("unsupported dynamic type construction");
}

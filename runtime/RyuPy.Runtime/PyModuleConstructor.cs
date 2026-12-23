// 构造普通未注册模块；只记录由此入口创建的对象，不从公开名字推导来源或修改 loader 能力。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal static partial class PyModuleConstructor
{
    private static readonly ConditionalWeakTable<PyModule, PyDict> Created = new();
    private const string Doc = "Create a module object.\n\nThe name must be a string; the optional doc argument can have any type.";

    internal static PyModule Create(object?[] args, string[] names, object?[] values)
    {
        var (text, name, doc) = Bind(args, names, values);
        var module = PyModuleInstances.CreateEmpty(text);
        var dict = (PyDict)module.GetAttr("__dict__")!;
        // CreateEmpty 已按定义顺序生成五键；保留 str 派生对象与任意 doc 身份。
        if (!ReferenceEquals(name, text)) dict.Set("__name__", name);
        dict.Set("__doc__", doc);
        Created.Add(module, dict);
        return module;
    }

    private static (string Text, object? Name, object? Doc) Bind(object?[] args, string[] names, object?[] values)
    {
        int count = args.Length + names.Length;
        if (count > 2)
            throw Error($"module() takes at most 2 {(args.Length == 0 ? "keyword " : "")}arguments ({count} given)");
        int key = Array.IndexOf(names, "name");
        if (key < 0 && args.Length == 0) throw Error("module() missing required argument 'name' (pos 1)");
        if (key >= 0 && args.Length != 0) throw Error("argument for module() given by name ('name') and position (1)");
        foreach (string keyword in names)
            if (keyword is not ("name" or "doc")) throw Error($"'{keyword}' is an invalid keyword argument for module()");
        object? name = key < 0 ? args[0] : values[key];
        if (name is IPyForeignObject or PyInstance { ForeignInstance: not null }) throw Unsupported("foreign name");
        if (!PyStringLayout.TryGet(name, out string text))
            throw Error($"module() argument 'name' must be str, not {(name is null or PyNone ? "None" : PyRepr.TypeName(name))}");
        int doc = Array.IndexOf(names, "doc");
        return (text, name, args.Length == 2 ? args[1] : doc >= 0 ? values[doc] : PyNone.Instance);
    }

    private static readonly PyTuple Bases = new([PyBaseObject.Type]);
    private static readonly PyTuple Mro = new([PyModuleIdentity.Root, PyBaseObject.Type]);
    private static readonly Initializer Init = new(null);

    internal static object TypeAttribute(string name) => name switch
    {
        "__name__" or "__qualname__" => "module",
        "__module__" => "builtins",
        "__class__" => PyType.Get("type"),
        "__base__" => PyBaseObject.Type,
        "__bases__" => Bases,
        "__mro__" => Mro,
        "__doc__" => Doc,
        "__init__" => Init,
        "__dict__" or "__new__" or "__dir__" or "__repr__" or "__annotations__" => throw Unsupported(name),
        _ => throw new PyAttributeError($"type object 'module' has no attribute '{name}'"),
    };

    // 精确构造实例只使用同一个 PyDict，数据描述符高于普通键。
    internal static bool TryAttribute(PyModule module, string name, out object? value)
    {
        value = null;
        if (!Created.TryGetValue(module, out var dict)) return false;
        if (name == "__dict__") value = dict;
        else if (dict.TryGet(name, out value)) return true;
#if NATIVE_MODULE_SUBCLASS
        else if (Subtypes.TryGetValue(module, out var type) && type.Attributes.TryGetValue(name, out var member))
            value = PyObject.Bind(member, type, module);
#endif
        else if (name == "__annotations__") dict.Set(name, value = new PyDict());
        else if (name == "__doc__") value = Doc;
        else if (name == "__init__") value = new Initializer(module);
        else if (name is "__new__" or "__dir__" or "__repr__") throw Unsupported(name);
#if NATIVE_MODULE_SUBCLASS
        else if (Subtypes.TryGetValue(module, out var owner))
        {
            if (dict.TryGet("__getattr__", out var callback))
            {
                try { value = PyOps.CallValue(callback, [name], [], []); return true; }
                catch (PyAttributeError) when (owner.Attributes.ContainsKey("__getattr__")) { }
            }
            if (owner.Attributes.TryGetValue("__getattr__", out var method))
                value = PyObject.InvokeBound(method, owner, module, [name], [], []);
            else throw new PyAttributeError(dict.TryGet("__name__", out var current)
                ? $"module '{current}' has no attribute '{name}'" : $"module has no attribute '{name}'");
        }
#endif
        else if (dict.TryGet("__getattr__", out var hook))
        {
            // 仅独立构造模块的普通缺名；保留类型描述符、缓存别名和外来协议边界。
            if (name.StartsWith("__", StringComparison.Ordinal) || hook is not (PyFunction or PyNone)
                || PyProvider.Current is not null || PyModules.IsPublishedAlias(module))
                throw Unsupported("module __getattr__");
            // 模块字典不绑定描述符。钩子自行决定是否缓存，异常由调用方处理。
            value = PyOps.CallValue(hook, [name], [], []);
        }
        else
        {
            string prefix = dict.TryGet("__name__", out var raw) && PyStringLayout.TryGet(raw, out var text)
                ? $"module '{text}'" : "module";
            throw new PyAttributeError($"{prefix} has no attribute '{name}'");
        }
        return true;
    }

    internal static string? Display(PyModule module)
    {
        if (!Created.TryGetValue(module, out var dict)) return null;
#if NATIVE_MODULE_SUBCLASS
        if (Subtypes.TryGetValue(module, out var owner) && owner.Attributes.ContainsKey("__getattr__"))
            throw Unsupported("custom module representation");
#endif
        if ((dict.TryGet("__spec__", out var spec) && spec is not (null or PyNone)) ||
            (dict.TryGet("__loader__", out var loader) && loader is not (null or PyNone)) ||
            dict.TryGet("__getattr__", out _))
            throw Unsupported("custom module representation");
        string name = dict.TryGet("__name__", out var raw) ? DisplayValue(raw) : "'?'";
        return dict.TryGet("__file__", out var file)
            ? $"<module {name} from {DisplayValue(file)}>" : $"<module {name}>";
    }

    private static string DisplayValue(object? value) => value is null or PyNone or string or int or long or bool
        ? PyRepr.Repr(value) : throw Unsupported("custom module name/file representation");

    private sealed class Initializer(PyModule? bound) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => bound is null ? "wrapper_descriptor" : "method-wrapper";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" => "__init__", "__qualname__" => "module.__init__", "__objclass__" => PyModuleIdentity.Root,
            "__self__" when bound is not null => bound,
            _ => throw Missing(name),
        };

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            PyModule? target = bound;
            if (target is null)
            {
                if (args.Length == 0) throw Error("descriptor '__init__' of 'module' object needs an argument");
                target = args[0] as PyModule ?? throw Error(
                    $"descriptor '__init__' requires a 'module' object but received a '{PyRepr.TypeName(args[0])}'");
                args = args[1..];
            }
            if (!Created.TryGetValue(target, out var dict)) throw Unsupported("reinitializing imported modules");
            var (_, name, doc) = Bind(args, names, values);
            dict.Set("__name__", name); dict.Set("__doc__", doc);
            dict.Set("__package__", PyNone.Instance); dict.Set("__loader__", PyNone.Instance);
            dict.Set("__spec__", PyNone.Instance);
            return PyNone.Instance;
        }
    }

    internal static PyTypeError Error(string message) => (PyTypeError)PyErrors.PrepareRaise(new PyTypeError(message));
    private static PyNotImplementedError Unsupported(string detail) => (PyNotImplementedError)PyErrors.PrepareRaise(
        new PyNotImplementedError("module(): " + detail + " is not supported"));
}

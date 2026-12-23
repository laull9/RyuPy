// 原生异常 note 的冷属性与根描述符。复用原异常实例字典和真实 list 内容，绝不重造异常链。
namespace RyuPy.Runtime;

internal static class PyExceptionNotes
{
    private const string Notes = "__notes__";
    private const string Method = "add_note";
    internal static readonly object Unbound = new Descriptor();

    internal static bool IsName(string name) => name is Notes or Method;
    internal static bool IsRoot(PyType type) => PyExceptionMatch.IsLocalExceptionClass(type);

    // 仅支持本机已有真实异常布局，不给任意外部对象发放字段写权限。
    private static void RequireNative(PyBaseException exception)
    {
        if (exception.ForeignObject is not null)
            throw new PyNotImplementedError("native exception notes require a native exception");
    }

    // 普通异常实例字典优先于非数据类成员；尚未实现的异常描述符及属性钩子不能被默默绕过。
    private static bool TryClassMember(PyBaseException exception, string name, out PyClass? owner, out object? raw)
    {
        RequireNative(exception);
        owner = null;
        raw = null;
        if (exception.PythonClass is not { } cls) return false;
        if (cls.TryLookup("__getattribute__", out _, out _) || cls.TryLookup("__getattr__", out _, out _))
            throw Unsupported();
        if (!cls.TryLookup(name, out PyClass foundOwner, out raw)) return false;
        owner = foundOwner;
        if (raw is PyProperty or IPyNativeDescriptor)
            throw Unsupported();
        PyClass? descriptor = raw is PyInstance instance ? instance.Class
            : raw is PyBaseException error ? error.PythonClass : null;
        if (descriptor is not null && (descriptor.TryLookup("__get__", out _, out _)
            || descriptor.TryLookup("__set__", out _, out _) || descriptor.TryLookup("__delete__", out _, out _)))
            throw Unsupported();
        return true;
    }

    private static bool TryRead(PyBaseException exception, string name, out object? value)
    {
        bool hasClass = TryClassMember(exception, name, out var owner, out var raw);
        if (exception.UserAttributes.TryGetValue(name, out value)) return true;
        if (hasClass) { value = PyObject.Bind(raw, owner!, exception); return true; }
        return false;
    }

    internal static object? Read(PyBaseException exception, string name)
    {
        if (TryRead(exception, name, out var value)) return value;
        if (name == Method) return new PyBuiltinMethod(exception, Method, CallBound);
        throw Missing(exception, name);
    }

    private static void GuardWrite(PyBaseException exception, string name, string hook)
    {
        TryClassMember(exception, name, out _, out _);
        if (exception.PythonClass is { } cls && cls.TryLookup(hook, out _, out _))
            throw Unsupported();
    }

    internal static void Write(PyBaseException exception, string name, object? value)
    {
        GuardWrite(exception, name, "__setattr__");
        exception.UserAttributes[name] = value;
    }

    internal static void Delete(PyBaseException exception, string name)
    {
        GuardWrite(exception, name, "__delattr__");
        if (!exception.UserAttributes.Remove(name)) throw Missing(exception, name);
    }

    // 内核与显式根描述符共享真正的原异常存储；不执行用户覆写 add_note/append/str。
    internal static object Add(PyBaseException exception, object? note)
    {
        RequireNative(exception);
        if (!PyStringLayout.TryGet(note, out _))
            throw new PyTypeError($"note must be a str, not '{PyRepr.TypeName(note)}'");
        if (!TryRead(exception, Notes, out var current))
        {
            current = new PyList();
            Write(exception, Notes, current);
        }
        if (!PyListLayout.TryGet(current, out var list))
            throw new PyTypeError("Cannot add note: __notes__ is not a list");
        list.Append(note);
        return PyNone.Instance;
    }

    private static object CallBound(object receiver, string _, object?[] args, string[] names, object?[] values)
    {
        var exception = (PyBaseException)receiver;
        return Call(exception, PyRepr.TypeName(exception), args, 0, names);
    }

    private static object Call(PyBaseException exception, string owner, object?[] args, int offset, string[] names)
    {
        if (names.Length != 0) throw new PyTypeError($"{owner}.add_note() takes no keyword arguments");
        int count = args.Length - offset;
        if (count != 1) throw new PyTypeError($"{owner}.add_note() takes exactly one argument ({count} given)");
        return Add(exception, args[offset]);
    }

    private sealed class Descriptor : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "method_descriptor";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" => Method,
            "__qualname__" => "BaseException.add_note",
            "__objclass__" => PyType.Get("BaseException"),
            "__class__" => PyType.Get(TypeName),
            _ => throw Missing(name),
        };

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            if (args.Length == 0) throw new PyTypeError("unbound method BaseException.add_note() needs an argument");
            if (args[0] is not PyBaseException exception)
                throw new PyTypeError($"descriptor 'add_note' for 'BaseException' objects doesn't apply to a '{PyRepr.TypeName(args[0])}' object");
            return Call(exception, "BaseException", args, 1, names);
        }
    }

    private static PyAttributeError Missing(PyBaseException exception, string name) =>
        new($"'{PyRepr.TypeName(exception)}' object has no attribute '{name}'");

    private static PyNotImplementedError Unsupported() =>
        new("native exception notes require ordinary attribute layout without custom descriptors");
}

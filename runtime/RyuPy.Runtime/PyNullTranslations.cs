// 真实纯原生NullTranslations无目录基础类。保留Python对象、字段、方法绑定和fallback顺序，不打开文件或提供GNUTranslations。
using System;

namespace RyuPy.Runtime;

internal static class PyNullTranslations
{
    // 本地PyFunction正文不压入源码帧；受控限额避免深fallback/回调终结CLR进程。
    // 这不是CPython递归上限。保留已有真实帧预算，额外本地深度不能安全证明时明确拒绝。
    private const int MaxNativeDepth = 128;
    [ThreadStatic] private static int depth;

    internal static PyClass Build()
    {
        // 同原生TestCase的普通直接构造模式；marked native，不能把这条公开接口偷作未认证派生类。
        var type = new PyClass("NullTranslations") { NativeDefinitionModule = "gettext", IsNativeRuntimeClass = true };
        type.SetAttr("__module__", "gettext");
        type.SetAttr("__qualname__", "NullTranslations");
        Install("__init__", ["self", "fp"], [null, PyNone.Instance], 1, Init);
        Method("_parse", ["self", "fp"], _ => PyNone.Instance);
        Method("add_fallback", ["self", "fallback"], AddFallback);
        Method("gettext", ["self", "message"], a => Translate(a, "gettext", false, false));
        Method("ngettext", ["self", "msgid1", "msgid2", "n"], a => Translate(a, "ngettext", false, true));
        Method("pgettext", ["self", "context", "message"], a => Translate(a, "pgettext", true, false));
        Method("npgettext", ["self", "context", "msgid1", "msgid2", "n"], a => Translate(a, "npgettext", true, true));
        Method("info", ["self"], a => PyObject.GetAttr(a[0], "_info"));
        Method("charset", ["self"], a => PyObject.GetAttr(a[0], "_charset"));
        return type;

        void Method(string name, string[] names, Func<object?[], object?> body) =>
            Install(name, names, new object?[names.Length], names.Length, body);

        void Install(string name, string[] names, object?[] defaults, int required, Func<object?[], object?> body)
        {
            var function = PyNativeFunctions.Create(name, names, defaults, required, args => Guarded(body, args));
            PyOps.FunctionModule(function, "gettext");
            function.SetMetadata("__qualname__", "NullTranslations." + name);
            type.SetAttr(name, function);
        }
    }

    private static object? Guarded(Func<object?[], object?> body, object?[] args)
    {
        if (PyTraceback.CaptureDepth() + depth >= PyTraceback.NativeRecursionLimit)
            throw new PyRecursionError("maximum recursion depth exceeded");
        if (depth >= MaxNativeDepth)
            throw new PyNotImplementedError("native NullTranslations call nesting exceeds bounded runtime support");
        depth++;
        try { return body(args); }
        finally { depth--; }
    }

    private static object Init(object?[] args)
    {
        object? self = args[0];
        PyObject.SetAttr(self, "_info", new PyDict());
        PyObject.SetAttr(self, "_charset", PyNone.Instance);
        PyObject.SetAttr(self, "_fallback", PyNone.Instance);
        if (args[1] is not (null or PyNone)) Call(self, "_parse", [args[1]]);
        return PyNone.Instance;
    }

    private static object? Call(object? self, string name, object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(self, name), args, [], []);

    private static object AddFallback(object?[] args)
    {
        object? self = args[0];
        // 真值判断可能执行用户代码并重绑fallback。只有真分支第二次真实读字段，再进行公开方法绑定。
        if (PyOps.Truthy(PyObject.GetAttr(self, "_fallback")))
            Call(PyObject.GetAttr(self, "_fallback"), "add_fallback", [args[1]]);
        else PyObject.SetAttr(self, "_fallback", args[1]);
        return PyNone.Instance;
    }

    private static object? Translate(object?[] args, string method, bool context, bool plural)
    {
        object? self = args[0];
        if (PyOps.Truthy(PyObject.GetAttr(self, "_fallback")))
            return Call(PyObject.GetAttr(self, "_fallback"), method, args[1..]);
        int message = context ? 2 : 1;
        // Null语义不读取目录，不强制消息/计数类型；n == 1 保留用户槽及真值规则。
        return !plural || PyOps.Compare(PyOps.Eq, args[^1] ?? PyNone.Instance, 1L)
            ? args[message] : args[message + 1];
    }
}

// 同步 ExitStack：实例独占退栈动作；普通 callback 的返回值不参与抑制。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class PyExitStack : PyNativeObject
{
    internal static readonly PyNativeType Type = new("ExitStack", "contextlib", Construct,
        value => value is PyExitStack);
    private Stack<Func<object?[], bool>> _exits = new();

    private static object Construct(object?[] args, string[] names, object?[] values)
    {
        if (args.Length != 0 || names.Length != 0)
            throw new PyTypeError("ExitStack() takes no arguments");
        if (PyTraceProduct.Enabled)
            throw new PyNotImplementedError("ExitStack does not support experimental trace V1");
        return new PyExitStack();
    }

    public override string TypeName => "ExitStack";

    public override object? GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__enter__" => PyNativeFunctions.Create(name, [], [], 0, _ => this),
        "__exit__" => PyNativeFunctions.Create(name, ["exc_type", "exc", "tb"], [null, null, null], 3,
            Unwind, ["posonly", "posonly", "posonly"]),
        "push" => PyNativeFunctions.Create(name, ["exit"], [null], 1, a => Push(a[0])),
        "enter_context" => PyNativeFunctions.Create(name, ["cm"], [null], 1, a => Enter(a[0])),
        "callback" => PyContextLib.Forward(name, Callback),
        "pop_all" => PyNativeFunctions.Create(name, [], [], 0, _ => Transfer()),
        "close" => PyNativeFunctions.Create(name, [], [], 0, _ =>
        {
            Unwind([PyNone.Instance, PyNone.Instance, PyNone.Instance]);
            return PyNone.Instance;
        }),
        _ => throw Missing(name),
    };

    private PyExitStack Transfer()
    {
        var next = new PyExitStack { _exits = _exits };
        _exits = new();
        return next;
    }

    private object? Callback(object?[] args, string[] names, object?[] values)
    {
        if (args.Length == 0)
            throw new PyTypeError("_BaseExitStack.callback() missing 1 required positional argument: 'callback'");
        object? action = args[0];
        object?[] saved = args[1..];
        string[] keywords = [.. names];
        object?[] named = [.. values];
        _exits.Push(_ =>
        {
            PyOps.CallValue(action, saved, keywords, named);
            return false;
        });
        return action;
    }

    // 按类型获取，忽略同名实例字段。用户类执行 type(cm).__exit__(cm, ...)；
    // 原生上下文管理器的显式协议已绑定接收者。方法在 enter 前固定。
    private static bool Lookup(object? value, string name, out object? method)
    {
        if (value is PyNativeObject native) return PyObject.TryGetNativeSpecial(native, name, out method);
        if (value is PyHTTPError http) { method = http.Attribute(name); return true; }
        if (PyObject.TypeOf(value) is PyClass cls)
        {
            object? raw;
            try { raw = PyObject.GetAttr(cls, name); }
            catch (PyAttributeError) { method = null; return false; }
            method = new PyBoundMethod(cls, value, raw);
            return true;
        }
        method = null;
        return false;
    }

    private object? Push(object? value)
    {
        Register(Lookup(value, "__exit__", out object? exit) ? exit : value);
        return value;
    }

    private void Register(object? exit) =>
        _exits.Push(details => PyOps.Truthy(PyOps.CallValue(exit, details, [], [])));

    private object? Enter(object? value)
    {
        if (!Lookup(value, "__enter__", out object? enter) || !Lookup(value, "__exit__", out object? exit))
        {
            object type = PyObject.TypeOf(value);
            string label = type switch
            {
                PyClass cls => $"{PyObject.GetAttr(cls, "__module__")}.{PyObject.GetAttr(cls, "__qualname__")}",
                PyNativeType native => $"{native.Module}.{native.Name}",
                _ => $"builtins.{PyRepr.TypeName(value)}",
            };
            throw new PyTypeError($"'{label}' object does not support the context manager protocol").WithCause(null);
        }
        object? result = PyOps.CallValue(enter, [], [], []);
        Register(exit);
        return result;
    }

    private object Unwind(object?[] details)
    {
        bool received = details[0] is not (null or PyNone);
        bool suppressed = false;
        PyBaseException? pending = null;
        PyBaseException? ambient = PyErrors.Current;
        // 每次先弹出再执行；回调新增、转移、递归关闭的动作按当前实时栈决定。
        while (_exits.TryPop(out var exit))
        {
            long depth = PyTraceback.CaptureDepth();
            try
            {
                if (!exit(details)) continue;
                suppressed = true;
                pending = null;
                details = [PyNone.Instance, PyNone.Instance, PyNone.Instance];
            }
            catch (PyBaseException error)
            {
                // 先接收回调真实帧，再恢复调用深度；不制造不存在的 Python contextlib 帧。
                PyOps.TracebackReceive(error, depth + 1);
                PyTraceback.PopTo(depth + 1);
                PyErrors.Prepare(error);
                RepairContext(error, details[1] as PyBaseException, ambient);
                pending = error;
                details = [PyObject.TypeOf(error), error, PyErrors.ExceptionTraceback(error)];
            }
        }
        if (pending is not null) throw pending;
        return received && suppressed;
    }

    private static void RepairContext(PyBaseException current, PyBaseException? previous, PyBaseException? ambient)
    {
        // 只修正链末端原来指向活动异常的边；close() 没有活动异常时不凭空造链。
        if (ambient is null || ReferenceEquals(previous, ambient)) return;
        var seen = new HashSet<PyBaseException>(ReferenceEqualityComparer.Instance);
        while (current.Context is { } next && !ReferenceEquals(next, previous) && seen.Add(current))
        {
            if (ReferenceEquals(next, ambient))
            {
                if (previous is null || !seen.Contains(previous)) current.Context = previous;
                return;
            }
            current = next;
        }
    }
}

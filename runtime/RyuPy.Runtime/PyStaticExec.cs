// 显式精确字典上的编译期 exec：源文本只为替换的调用目标保留。运行期不解析、不解释任何字符串。
using System;

namespace RyuPy.Runtime;

internal static class PyStaticExec
{
    private sealed record State(PyDict? Globals, PyDict? Locals, object? Builtins, object? Result);

    internal static object? Invoke(string operation, object?[] a)
    {
        if (operation == "@exec-begin")
        {
            if (!ReferenceEquals(a[0], PyOps.BuiltinFunction("exec")))
                return new State(null, null, null, PyOps.CallValue(a[0], a[1..], [], []));
            // 经审计传播域另有帧所有权合同；未准入前不让合成帧介入。
            if (PyTraceProduct.Enabled)
                throw PyTraceProduct.NativeFresh(new PyNotImplementedError("literal exec is not admitted in trace V1"));
            if (a[2] is not PyDict g)
            {
                if (a[2] is PyNone || PyDictLayout.TryGet(a[2], out _))
                    throw Unsupported();
                throw new PyTypeError($"exec() globals must be a dict, not {PyRepr.TypeName(a[2])}");
            }
            var l = a.Length == 3 || a[3] is PyNone ? g : a[3] as PyDict ?? throw Unsupported();
            if (!g.TryGet("__builtins__", out var b))
                g.Set("__builtins__", b = PyModuleBuiltins.Default);
            PyTraceback.CheckDepth();
            return new State(g, l, b, PyNone.Instance);
        }
        var s = (State)a[0]!;
        if (operation == "@exec-end") return s.Result;
        if (s.Globals is null) return s;
        long depth = PyTraceback.PushFrame("<string>", "<module>");
        try
        {
            PyTraceback.SetLine(checked((int)(long)a[3]!));
            var rhs = operation == "@exec-copy" ? Lookup(s, (string)a[2]!) : a[2];
            s.Locals!.Set(a[1], rhs);
        }
        catch (PyBaseException error)
        {
            if (!PyTraceProduct.Enabled) PyTraceback.Attach(error);
            throw;
        }
        finally { PyTraceback.PopTo(depth); }
        return s;
    }

    private static object? Lookup(State s, string name)
    {
        if (s.Locals!.TryGet(name, out var v)) return v;
        if (!ReferenceEquals(s.Locals, s.Globals) && s.Globals!.TryGet(name, out v)) return v;
        if (s.Builtins is not PyDict builtins) throw Unsupported();
        if (builtins.TryGet(name, out v)) return v;
        if (ReferenceEquals(builtins, PyModuleBuiltins.Default) && PyModuleBuiltins.IsUnsupported(name))
            throw Unsupported();
        throw Missing(name);
    }

    private static PyNameError Missing(string name)
    {
        var error = new PyNameError($"name '{name}' is not defined");
        error.UserAttributes["name"] = name;
        return error;
    }

    private static PyNotImplementedError Unsupported() =>
        new("native literal exec requires explicit plain dictionary namespaces");
}

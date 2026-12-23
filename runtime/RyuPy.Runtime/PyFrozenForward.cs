#if NATIVE_FROZEN_FORWARD
// 经静态 AST 冻结的单一转发形状。字符串仅参与逐字节等价匹配；不解析、不执行、不求值。
// 执行的是此预编译 thunk，不是从 Python 字节码动态生成的方法。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal sealed class PyFrozenForward
{
    private sealed record Token(CompiledCodeSource Unit, string Filename, string Name, string Target,
        string[] Positional, string[] KeywordOnly, string Rest);
    private readonly Token _code;
    // __code__ 不能令供体函数及其 globals 永远存活；直接生成的函数才有这份全局环境。
    private static readonly ConditionalWeakTable<PyFunction, PyDict> Environments = new();
    internal static bool TryGlobals(PyFunction fn, out PyDict? globals) =>
        Environments.TryGetValue(fn, out globals);
    internal string Filename => _code.Filename;

    private PyFrozenForward(Token code) => _code = code;

    private PyFunction Create(PyDict globals)
    {
        Token code = _code;
        string[] names = [..code.Positional, ..code.KeywordOnly, code.Rest];
        var kinds = new string[names.Length];
        Array.Fill(kinds, "pos", 0, code.Positional.Length);
        Array.Fill(kinds, "kwonly", code.Positional.Length, code.KeywordOnly.Length);
        kinds[^1] = "varkw";
        var signature = PySignature.Create(code.Name, names, kinds, new string[names.Length]);
        PyFunctionDefinition.RegisterSource(signature, code.Name, 1, code.Unit);
        PyForwardCode.Register(signature, 2);
        var root = new PyFunction(code.Name, signature, Invoke, new object?[names.Length], false);
        Environments.Add(root, globals);
        return root;
    }

    private static CompiledCodeSource Source() =>
        PyTraceback.CallerSource(1).Code is { IsInstance: false } unit ? unit : throw Reject("caller");

    internal static object Select(object?[] args)
    {
        if (args is not [PyTuple table, string source, string filename, "exec"] ||
            filename.Contains('\0') || table.Length < 8 || (table.Length - 2) % 6 != 0)
            throw Reject("compile arguments");
        var unit = Source();
        var data = table.Items;
        if (data[0] is not string owner || owner != unit.InitialName || data[1] is not string { Length: 64 })
            throw Reject("source owner");
        for (int i = 2; i < table.Length; i += 6)
        {
            if (data[i] is not string original || !string.Equals(original, source, StringComparison.Ordinal)) continue;
            if (data[i+1] is string name && data[i+2] is string target && data[i+3] is string pos &&
                data[i+4] is string kw && data[i+5] is string rest)
                return new Token(unit, filename, name, target, pos.Split(','), kw.Split(','), rest);
        }
        throw Reject("unregistered source");
    }

    internal static object Publish(object?[] args)
    {
        if (args is not [Token token, PyDict globals, PyDict locals] || !ReferenceEquals(token.Unit, Source())
            || ReferenceEquals(globals, locals) || locals.Count != 0)
            throw Reject("exec arguments");
        foreach (var (key, value) in globals.Entries())
        {
            if (key is not string name || name.StartsWith("__", StringComparison.Ordinal))
                throw Reject("global bindings");
        }
        globals.Set("__builtins__", PyModuleBuiltins.Default);
        var result = new PyFrozenForward(token).Create(globals);
        locals.Set(token.Name, result);
        return PyNone.Instance;
    }

    private PyModule Destination()
    {
        if (!PyModules.TryCached(_code.Unit.InitialName, out var module) || !module.OwnsLegacyGlobals(_code.Unit))
            throw Reject("module identity");
        return module;
    }

    internal static object Merge(object?[] args)
    {
        if (args is not [PyFunction target, PyFunction donor] || donor.Body.Target is not PyFrozenForward image
            || !ReferenceEquals(image._code.Unit, Source()) || !Environments.TryGetValue(donor, out var globals)
            || !ReferenceEquals(target.Body.Target, image) || ReferenceEquals(target, donor))
            throw Reject("globals update");
        var module = image.Destination();
        foreach (var (key, value) in globals.Entries())
        {
            if (key is not string name || (name.StartsWith("__", StringComparison.Ordinal) &&
                (name != "__builtins__" || !ReferenceEquals(value, PyModuleBuiltins.Default))))
                throw Reject("globals changed");
        }
        foreach (var (key, value) in globals.Entries())
            module.SetAttr((string)key!, value);
        return PyNone.Instance;
    }

    private object? Invoke(PyFunction self, object?[] args, string[] kwNames, object?[] kwValues)
    {
        var bound = PyBinder.Bind(self.Signature, args, kwNames, kwValues, self.Defaults);
        object? callable;
        if (Environments.TryGetValue(self, out var globals))
        {
            if (!globals.TryGet(_code.Target, out callable)) callable = Fallback();
        }
        else
        {
            var module = Destination();
            try { callable = module.GetAttr(_code.Target); }
            catch (PyAttributeError) { callable = Fallback(); }
        }
        int count = _code.Positional.Length;
        var rest = (PyDict)bound[^1]!;
        string[] names = new string[_code.KeywordOnly.Length + rest.Count];
        object?[] values = new object?[names.Length];
        Array.Copy(_code.KeywordOnly, names, _code.KeywordOnly.Length);
        Array.Copy(bound, count, values, 0, _code.KeywordOnly.Length);
        int index = _code.KeywordOnly.Length;
        foreach (var (key, value) in rest.Entries())
        {
            if (key is not string name) throw Reject("non-string keyword");
            names[index] = name;
            values[index++] = value;
        }
#if CIL_ENTRY_PROBE
        CilEntryProbe.Frozen(_code.Unit.InitialName, _code.Name, _code.Target);
#endif
        return PyOps.CallValue(callable, bound[..count], names, values);
    }

    private object? Fallback()
    {
        if (PyModuleBuiltins.Default.TryGet(_code.Target, out object? builtin)) return builtin;
        if (PyModuleBuiltins.IsUnsupported(_code.Target)) throw Reject("builtin fallback");
        throw new PyNameError($"name '{_code.Target}' is not defined");
    }
    private static PyNotImplementedError Reject(string detail) =>
        new("unsupported frozen forwarding " + detail);
}
#endif

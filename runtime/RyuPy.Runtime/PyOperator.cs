// operator 的有限公开函数；算术和增量赋值复用语言入口，富比较共享原始值协议。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>常用二元 operator API；未实现的名称不导出。</summary>
internal static class PyOperator
{
    private static readonly Lazy<Dictionary<string, object?>> Attributes = new(Build);
    /// <summary>驻留模块属性，函数签名只构造一次。</summary>
    internal static Dictionary<string, object?> CreateAttributes() => Attributes.Value;
    private static Dictionary<string, object?> Build()
    {
        var result = new Dictionary<string, object?>(StringComparer.Ordinal);
        result["attrgetter"] = PyAttrGetter.Type;
        result["itemgetter"] = PyItemGetter.Type;
        Add("add", args => PyOps.Binary(PyOps.Add, args[0]!, args[1]!));
        Add("iadd", args => PyOps.InPlaceBinary(PyOps.Add, args[0]!, args[1]!));
        foreach (var (name, op) in new[] { ("eq", PyOps.Eq), ("ne", PyOps.Ne),
            ("lt", PyOps.Lt), ("le", PyOps.Le), ("gt", PyOps.Gt), ("ge", PyOps.Ge) })
            Add(name, args => PyOrdinaryRichComparison.TryCompare(op, args[0]!, args[1]!, out object? value)
                ? value : PyOps.BoxBool(PyOps.Compare(op, args[0]!, args[1]!)));
        // Expose only native numeric and ordinary-class operator domains.
        foreach (var (name, op) in new[] {
            ("sub", PyOps.Sub), ("mul", PyOps.Mul), ("truediv", PyOps.TrueDiv),
            ("floordiv", PyOps.FloorDiv), ("mod", PyOps.Mod), ("pow", PyOps.Pow),
            ("lshift", PyOps.LShift), ("rshift", PyOps.RShift), ("matmul", PyOps.MatMul)
        })
        {
            AddNumeric(result, name, 2, a => PyOps.Binary(op, a[0]!, a[1]!));
            AddNumeric(result, "i" + name, 2, a => PyOps.InPlaceBinary(op, a[0]!, a[1]!));
        }
        AddNumeric(result, "neg", 1, a => PyOps.Unary(PyOps.Neg, a[0]!));
        AddNumeric(result, "invert", 1, a => PyOps.Unary(PyOps.Invert, a[0]!));
        AddNumeric(result, "inv", 1, a => PyOps.Unary(PyOps.Invert, a[0]!));
        AddNumeric(result, "abs", 1, a => PyOps.AbsValue(a[0]!));
        AddNumeric(result, "and_", 2, a => PyOps.Binary(PyOps.BitAnd, a[0]!, a[1]!), "__and__");
        AddNumeric(result, "or_", 2, a => PyOps.Binary(PyOps.BitOr, a[0]!, a[1]!), "__or__");
        AddNumeric(result, "xor", 2, a => PyOps.Binary(PyOps.BitXor, a[0]!, a[1]!));
        AddNumeric(result, "iand", 2, a => PyOps.InPlaceBinary(PyOps.BitAnd, a[0]!, a[1]!));
        AddNumeric(result, "ior", 2, a => PyOps.InPlaceBinary(PyOps.BitOr, a[0]!, a[1]!));
        AddNumeric(result, "ixor", 2, a => PyOps.InPlaceBinary(PyOps.BitXor, a[0]!, a[1]!));
        AddNumeric(result, "pos", 1, a => PyOps.Unary(PyOps.Pos, a[0]!));
        return result;
        void Add(string name, Func<object?[], object?> body) => result[name] = PyNativeFunctions.Create(
            name, ["a", "b"], [null, null], 2, body, ["posonly", "posonly"]);
    }

    // _operator's C positional-only call contract is local to these new functions.
    // Keep the ordinary binder and existing operator exports unchanged.
    private static void AddNumeric(Dictionary<string, object?> result, string name, int count,
        Func<object?[], object?> operation, string? alias = null)
    {
        var signature = count == 1
            ? PySignature.Create(name, ["a"], ["posonly"], ["0"])
            : PySignature.Create(name, ["a", "b"], ["posonly", "posonly"], ["0", "0"]);
        var function = new PyFunction(name, signature, (_, args, names, _) =>
        {
            if (names.Length != 0)
                throw new PyTypeError($"_operator.{name}() takes no keyword arguments");
            if (args.Length != count)
                throw new PyTypeError(count == 1
                    ? $"_operator.{name}() takes exactly one argument ({args.Length} given)"
                    : $"{name} expected 2 arguments, got {args.Length}");
            foreach (object? value in args)
                if (!NativeNumericDomain(value))
                    throw new PyNotImplementedError("operator numeric callable requires native numeric or ordinary class operands");
            return operation(args) ?? PyNone.Instance;
        }, [], false);
        PyOps.FunctionModule(function, "operator");
        result[name] = function;
        result[alias ?? ("__" + name + "__")] = function;
    }

    private static bool NativeNumericDomain(object? value) => PyInt.IsInt(value)
        || value is double or PyComplex
        || value is PyInstance instance && instance.GetType() == typeof(PyInstance)
            && instance.ForeignInstance is null && instance.Class.HasOrdinaryLexicalLayout;
}

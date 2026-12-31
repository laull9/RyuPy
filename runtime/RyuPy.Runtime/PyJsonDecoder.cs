using System;
using System.Numerics;

namespace RyuPy.Runtime;

/// <summary>普通原生 JSONDecoder：真实配置实例、独立调用状态，不开放扫描器内部或派生布局。</summary>
internal sealed class PyJsonDecoder : PyNativeObject
{
    private static readonly PyFunction Constructor = PyNativeFunctions.Create("JSONDecoder.__init__",
        ["self", "object_hook", "parse_float", "parse_int", "parse_constant", "strict", "object_pairs_hook"],
        [null, PyNone.Instance, PyNone.Instance, PyNone.Instance, PyNone.Instance, true, PyNone.Instance], 1,
        a => new PyJsonDecoder(a[1], a[2], a[3], a[4], a[5], a[6]),
        ["pos", "kwonly", "kwonly", "kwonly", "kwonly", "kwonly", "kwonly"]);

    // 使用真实原生类型而非工厂函数伪装类；顶层 json 导出该类型。
    internal static readonly PyNativeType Type = new("JSONDecoder", "json.decoder",
        (args, names, values) => Constructor.Invoke([PyNone.Instance, .. args], names, values),
        value => value is PyJsonDecoder);

    private readonly object? _objectHook, _pairsHook, _parseInt, _parseFloat, _parseConstant;
    private readonly bool _strict;

    private PyJsonDecoder(object? objectHook, object? parseFloat, object? parseInt,
        object? parseConstant, object? strict, object? pairsHook)
    {
        _objectHook = objectHook;
        // CPython 按声明顺序求三个 or 默认值的真值，随后创建 scanner 时求 strict 真值。
        _parseFloat = PyOps.Truthy(parseFloat) ? parseFloat : null;
        _parseInt = PyOps.Truthy(parseInt) ? parseInt : null;
        _parseConstant = PyOps.Truthy(parseConstant) ? parseConstant : null;
        _strict = PyOps.Truthy(strict);
        _pairsHook = pairsHook;
    }

    public override string TypeName => "JSONDecoder";
    public override object? GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "decode" => PyNativeFunctions.Create(name, ["s"], [null], 1, a =>
            Parser(RequireText(a[0], false)).Decode()),
        "raw_decode" => PyNativeFunctions.Create(name, ["s", "idx"], [null, 0L], 1, a =>
        {
            // _json.scan_once 先绑定 ssize_t 索引再检查字符串类型。
            long index = Index(a[1]);
            return Parser(RequireText(a[0], true)).RawDecode(index);
        }),
        _ => throw Missing(name),
    };

    // 每次调用独立解析状态；回调可以再进入同一配置实例而不破坏外层偏移。
    private PyJsonParser Parser(string text) =>
        new(text, _objectHook, _pairsHook, _parseInt, _parseFloat, _parseConstant, _strict);

    private static string RequireText(object? value, bool raw)
    {
        if (value is string text) return text;
        if (value is PyStringInstance or IPyForeignObject
            || value is PyInstance { ForeignInstance: not null })
            throw new PyNotImplementedError("JSONDecoder string subclasses and foreign text are not supported");
        string type = PyRepr.TypeName(value);
        if (raw) throw new PyTypeError($"first argument must be a string, not {type}");
        if (value is PyBytes or PyByteArray)
            throw new PyTypeError("cannot use a string pattern on a bytes-like object");
        throw new PyTypeError($"expected string or bytes-like object, got '{type}'");
    }

    private static long Index(object? value)
    {
        if (value is bool or int or long or BigInteger)
        {
            BigInteger index = PyInt.ToBigInteger(value);
            if (index < long.MinValue || index > long.MaxValue)
                throw new PyOverflowError("Python int too large to convert to C ssize_t");
            return (long)index;
        }
        if (value is PyInstance or IPyForeignObject or PyNativeObject)
            throw new PyNotImplementedError("JSONDecoder custom index protocol is not supported");
        throw new PyTypeError($"'{PyRepr.TypeName(value)}' object cannot be interpreted as an integer");
    }
}

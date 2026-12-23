// 仅复制到临时 runtime。真正的四元组与每实例字段分开，别名字典也不跨注册表共用。
using System;
using System.Collections.Generic;
using System.Text;
using Utf8Prototype;

namespace RyuPy.Runtime;

internal sealed class Utf8Registry
{
    private readonly Dictionary<string, Utf8Info> entries = new(StringComparer.Ordinal);
    private readonly Utf8Encoder encode = new();
    private readonly PyFunction decode;

    internal Utf8Registry()
    {
        decode = PyNativeFunctions.Create("decode", ["input", "errors"], [null, "strict"], 1, args =>
        {
            var bytes = PyBinaryBuffer.Read(args[0]);
            if (args[1] is not (null or PyNone) && !PyStringLayout.TryGet(args[1], out _))
                throw new PyTypeError($"utf_8_decode() argument 2 must be str or None, not {PyRepr.TypeName(args[1])}");
            CheckStrict(args[1]);
            var result = StrictUtf8.Decode(bytes, final: true);
            return new PyTuple([result.Text, (long)result.Consumed]);
        });
        decode.SetMetadata("__module__", "encodings.utf_8");
    }

    internal static void CheckStrict(object? errors)
    {
        if (errors is null or PyNone) return;
        if (!PyStringLayout.TryGet(errors, out string value) || value != "strict")
            throw new PyNotImplementedError("private UTF-8 prototype requires strict errors");
    }

    // 不是公开 lookup。未命中只表示此阶段不接管，不吞错，不调用 hook，不做负缓存。
    internal Utf8Info? Find(object? argument)
    {
        if (!PyStringLayout.TryGet(argument, out string text))
        {
            string type = argument is null or PyNone ? "None" : PyRepr.TypeName(argument);
            throw new PyTypeError($"lookup() argument must be str, not {type}");
        }
        var key = new StringBuilder(text.Length);
        bool pending = false;
        for (int i = 0; i < text.Length;)
        {
            char ch = text[i];
            int width = PyText.CodePointWidth(text, i);
            if (width == 1 && char.IsSurrogate(ch)) StrictUtf8.Encode(argument!);
            i += width;
            if (ch != '.' && !char.IsAsciiLetterOrDigit(ch))
            {
                pending = key.Length != 0;
                continue;
            }
            if (pending) key.Append('_');
            pending = false;
            key.Append(char.ToLowerInvariant(ch));
        }
        if (text.Contains('\0')) throw new PyValueError("embedded null character");
        string normalized = key.ToString();
        if (entries.TryGetValue(normalized, out Utf8Info? cached)) return cached;
        string module = PyLocaleAliases.Codec(normalized) ?? PyLocaleAliases.Codec(normalized.Replace('.', '_')) ?? normalized;
        if (module != "utf_8") return null;
        var next = new Utf8Info(encode, decode, Utf8Device.ReaderType, Utf8Device.WriterType,
            Utf8Device.EncoderType, Utf8Device.DecoderType, "utf-8", PyNone.Instance);
        entries.Add(normalized, next);
        return next;
    }
}

internal sealed class Utf8Info : PyTuple
{
    internal static readonly PyNativeType Type = new("CodecInfo", "codecs", Construct, x => x is Utf8Info, "tuple");
    internal readonly PyDict Fields = new();

    static Utf8Info()
    {
        Type.SetAttr("_is_text_encoding", true);
        Type.SetAttr("__base__", PyType.Get("tuple"));
        Type.SetAttr("__bases__", new PyTuple([PyType.Get("tuple")]));
    }

    internal Utf8Info(object? encode, object? decode, object? reader, object? writer,
        object? encoder, object? decoder, object? name, object? text) : base([encode, decode, reader, writer])
    {
        Fields.Set("name", name); Fields.Set("encode", encode); Fields.Set("decode", decode);
        Fields.Set("incrementalencoder", encoder); Fields.Set("incrementaldecoder", decoder);
        Fields.Set("streamwriter", writer); Fields.Set("streamreader", reader);
        if (text is not (null or PyNone)) Fields.Set("_is_text_encoding", text);
    }

    private static object Construct(object?[] args, string[] names, object?[] values)
    {
        var none = PyNone.Instance;
        var a = PyInspectModule.Arguments("CodecInfo",
            ["encode", "decode", "streamreader", "streamwriter", "incrementalencoder", "incrementaldecoder", "name", "_is_text_encoding"],
            ["pos", "pos", "pos", "pos", "pos", "pos", "pos", "kwonly"],
            [null, null, none, none, none, none, none, none], 2, args, names, values);
        return new Utf8Info(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]);
    }

    internal object? Attribute(string key)
    {
        if (key == "__class__") return Type;
        if (key == "__dict__") return Fields;
        if (Fields.TryGet(key, out object? value)) return value;
        return key switch
        {
            "_is_text_encoding" => Type.GetAttr(key),
            "count" or "index" or "__len__" => PyOps.PrepareMethod(this, key),
            _ => throw new PyAttributeError($"'CodecInfo' object has no attribute '{key}'")
        };
    }

    internal void Update(string key, object? value, bool remove)
    {
        if (key is "__class__" or "__dict__") throw new PyNotImplementedError("structural attribute change");
        if (!remove) Fields.Set(key, value);
        else if (!Fields.DeleteIfPresent(key)) throw new PyAttributeError(key);
    }

    internal string Display()
    {
        long id = PyCast.ToInt64(PyOps.CallBuiltin("id", [this], [], []));
        return $"<codecs.CodecInfo object for encoding {PyRepr.Str(Attribute("name"))} at 0x{id:x}>";
    }
}

internal sealed class Utf8Encoder : PyNativeObject, IPyNativeCallable
{
    public override string TypeName => "builtin_function_or_method";
    public override object? GetAttr(string name) => name switch
    {
        "__name__" => "utf_8_encode", "__module__" => "_codecs",
        _ => throw Missing(name)
    };

    public object Invoke(object?[] args, string[] names, object?[] values)
    {
        if (names.Length > 0) throw new PyTypeError("_codecs.utf_8_encode() takes no keyword arguments");
        if (args.Length == 0) throw new PyTypeError("utf_8_encode expected at least 1 argument, got 0");
        if (args.Length > 2) throw new PyTypeError($"utf_8_encode expected at most 2 arguments, got {args.Length}");
        if (!PyStringLayout.TryGet(args[0], out _))
            throw new PyTypeError($"utf_8_encode() argument 1 must be str, not {(args[0] is null or PyNone ? "None" : PyRepr.TypeName(args[0]))}");
        if (args.Length == 2)
        {
            if (args[1] is not (null or PyNone) && !PyStringLayout.TryGet(args[1], out _))
                throw new PyTypeError($"utf_8_encode() argument 2 must be str or None, not {PyRepr.TypeName(args[1])}");
            Utf8Registry.CheckStrict(args[1]);
        }
        var result = StrictUtf8.Encode(args[0]!);
        return new PyTuple([result.Data, (long)result.Consumed]);
    }
}

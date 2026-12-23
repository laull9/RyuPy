// 只登记实际可执行的三个编码；别名共享本族真实方法和设备类型，不共享各自的CodecInfo可变字段。
using System;

namespace RyuPy.Runtime;

internal sealed class PyCodecSpec
{
    internal readonly PyCodecKind Kind;
    internal readonly string Encoding, CanonicalName, Module, Prefix;
    internal readonly object Encoder, Decoder;
    internal readonly PyNativeType ReaderType, WriterType, IncrementalEncoderType, IncrementalDecoderType;

    internal PyCodecSpec(PyCodecKind kind)
    {
        Kind = kind;
        Encoding = kind switch { PyCodecKind.Utf8 => "utf-8", PyCodecKind.Ascii => "ascii", _ => "latin-1" };
        CanonicalName = kind == PyCodecKind.Latin1 ? "iso8859-1" : Encoding;
        Prefix = kind switch { PyCodecKind.Utf8 => "utf_8", PyCodecKind.Ascii => "ascii", _ => "latin_1" };
        Module = "encodings." + Prefix;
        Encoder = new Builtin(this, true);
        if (kind == PyCodecKind.Utf8)
        {
            var decode = PyNativeFunctions.Create("decode", ["input", "errors"], [null, "strict"], 1, a => Decode(a[0], a[1]));
            decode.SetMetadata("__module__", Module);
            Decoder = decode;
        }
        else Decoder = new Builtin(this, false);
        ReaderType = PyCodecDevice.Make(this, PyCodecDevice.Role.Reader);
        WriterType = PyCodecDevice.Make(this, PyCodecDevice.Role.Writer);
        IncrementalEncoderType = PyCodecDevice.Make(this, PyCodecDevice.Role.Encoder);
        IncrementalDecoderType = PyCodecDevice.Make(this, PyCodecDevice.Role.Decoder);
    }

    internal PyCodecInfo Info() => new(Encoder, Decoder, ReaderType, WriterType,
        IncrementalEncoderType, IncrementalDecoderType, CanonicalName, PyNone.Instance);

    internal static PyBaseException Own(PyBaseException error) => (PyBaseException)PyErrors.PrepareRaise(error);

    internal static void ValidateOption(object value, string raw)
    {
        // C的utf-8字符串转换先于NUL检测；复用既有真实UnicodeEncodeError字段/坐标。
        if (raw.AsSpan().IndexOfAnyInRange((char)0xd800, (char)0xdfff) >= 0)
            PyTextEncoder.ValidateName(value, raw);
        if (raw.Contains('\0')) throw Own(new PyValueError("embedded null character"));
    }

    internal string ErrorName(object? value, bool encode)
    {
        if (value is null or PyNone) return "strict";
        if (!PyStringLayout.TryGet(value, out var raw))
            throw Own(new PyTypeError($"{Prefix}_{(encode ? "encode" : "decode")}() argument 2 must be str or None, not {PyRepr.TypeName(value)}"));
        ValidateOption(value, raw);
        return raw;
    }

    internal (PyBytes Bytes, long Consumed) Encode(object? input, object? errors)
    {
        if (!PyStringLayout.TryGet(input, out var text))
            throw Own(new PyTypeError($"{Prefix}_encode() argument 1 must be str, not {(input is null or PyNone ? "None" : PyRepr.TypeName(input))}"));
        string policy = ErrorName(errors, true);
        return (PyTextEncoder.Encode(input!, text, Encoding, policy), PyText.Length(text));
    }

    internal PyTuple Decode(object? input, object? errors)
    {
        var bytes = PyBinaryBuffer.Read(input);
        var result = PyCodecDecoder.Decode(Kind, bytes, true, ErrorName(errors, false));
        return new PyTuple([result.Text, (long)result.Consumed]);
    }

    private sealed class Builtin(PyCodecSpec codec, bool encode) : PyNativeObject, IPyNativeCallable
    {
        private string Name => codec.Prefix + (encode ? "_encode" : "_decode");
        public override string TypeName => "builtin_function_or_method";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" or "__qualname__" => Name, "__module__" => "_codecs",
            "__class__" => PyType.Get("builtin_function_or_method"),
            _ => throw Missing(name),
        };
        public object Invoke(object?[] args, string[] names, object?[] values)
        {
            if (names.Length != 0) throw Own(new PyTypeError($"_codecs.{Name}() takes no keyword arguments"));
            if (args.Length == 0) throw Own(new PyTypeError($"{Name} expected at least 1 argument, got 0"));
            if (args.Length > 2) throw Own(new PyTypeError($"{Name} expected at most 2 arguments, got {args.Length}"));
            object? errors = args.Length == 2 ? args[1] : "strict";
            if (!encode) return codec.Decode(args[0], errors);
            var result = codec.Encode(args[0], errors);
            return new PyTuple([result.Bytes, result.Consumed]);
        }
    }
}

// 以显式类型身份选择四种 UTF-8 设备，不用类型名或字符串接管其它设备。
using System;
using Utf8Prototype;

namespace RyuPy.Runtime;

internal sealed class Utf8Device : PyNativeObject
{
    internal static readonly PyNativeType ReaderType = Make("StreamReader", true);
    internal static readonly PyNativeType WriterType = Make("StreamWriter", true);
    internal static readonly PyNativeType EncoderType = Make("IncrementalEncoder", false);
    internal static readonly PyNativeType DecoderType = Make("IncrementalDecoder", false);
    internal readonly PyNativeType Kind;
    private readonly Reader? reader;
    private readonly Writer? writer;
    private readonly Incremental? decoder;
    private readonly object? stream;
    private readonly object? errors;

    private static PyNativeType Make(string name, bool stream)
    {
        PyNativeType? kind = null;
        kind = new(name, "encodings.utf_8", (args, names, values) =>
        {
            var a = stream
                ? PyInspectModule.Arguments(name, ["stream", "errors"], ["pos", "pos"], [null, "strict"], 1, args, names, values)
                : PyInspectModule.Arguments(name, ["errors"], ["pos"], ["strict"], 0, args, names, values);
            Utf8Registry.CheckStrict(a[^1]);
            return new Utf8Device(kind!, stream ? a[0] : null, a[^1]);
        }, x => x is Utf8Device d && ReferenceEquals(d.Kind, kind));
        return kind;
    }

    private Utf8Device(PyNativeType kind, object? source, object? errors)
    {
        Kind = kind; stream = source; this.errors = errors;
        if (kind == ReaderType) reader = new Reader(source!);
        if (kind == WriterType) writer = new Writer(source!);
        if (kind == DecoderType) decoder = new Incremental();
    }

    public override string TypeName => Kind.Name;

    public override object? GetAttr(string name)
    {
        if (name == "__class__") return Kind;
        if (name == "errors") return errors;
        if (name == "stream" && (reader != null || writer != null)) return stream;
        if (name == "reset") return PyNativeFunctions.Create(name, [], [], 0, _ =>
        {
            decoder?.Reset(); reader?.Reset(); return PyNone.Instance;
        });
        if (reader != null) return name switch
        {
            "bytebuffer" => reader.PendingBytes, "charbuffer" => reader.PendingText,
            "read" => PyNativeFunctions.Create(name, ["size", "chars", "firstline"], [-1L, -1L, false], 0, a =>
            {
                if (PyOps.Truthy(a[2])) throw new PyNotImplementedError("firstline");
                return reader.Read(Count(a[0]), Count(a[1]));
            }),
            "seek" => PyNativeFunctions.Create(name, ["offset", "whence"], [null, 0L], 1, a =>
            { reader.Seek(Count(a[0]), Count(a[1])); return PyNone.Instance; }),
            _ => throw Missing(name),
        };
        if (writer != null) return name switch
        {
            "write" => PyNativeFunctions.Create(name, ["object"], [null], 1, a =>
            { writer.Write(a[0]!); return PyNone.Instance; }),
            _ => throw Missing(name),
        };
        return name switch
        {
            "getstate" => PyNativeFunctions.Create(name, [], [], 0, _ =>
                decoder == null ? 0L : new PyTuple([decoder.Save(), 0L])),
            "setstate" => PyNativeFunctions.Create(name, ["state"], [null], 1, a =>
            {
                if (decoder != null && a[0] is PyTuple { Items: [PyBytes prefix, 0L] }) decoder.Restore(prefix);
                else if (decoder != null || a[0] is not 0L) throw new PyNotImplementedError("external state");
                return PyNone.Instance;
            }),
            "decode" when decoder != null => PyNativeFunctions.Create(name, ["input", "final"], [null, false], 1,
                a => decoder.Decode(a[0]!, PyOps.Truthy(a[1]))),
            "encode" when Kind == EncoderType => PyNativeFunctions.Create(name, ["input", "final"], [null, false], 1,
                a => StrictUtf8.Encode(a[0]!).Data),
            _ => throw Missing(name),
        };
    }

    private static long Count(object? input) => input is long n ? n : throw new PyNotImplementedError("non-int size");
}

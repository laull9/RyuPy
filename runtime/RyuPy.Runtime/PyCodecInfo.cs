// CodecInfo 的四个不可变元组槽与Python可变实例字段是真实分开的；复用既有tuple协议和实际codec元数据。
namespace RyuPy.Runtime;

internal sealed class PyCodecInfo : PyTuple
{
    internal static readonly PyNativeType Type = new("CodecInfo", "codecs", Construct, value => value is PyCodecInfo, "tuple");
    internal readonly PyDict Fields = new();

    static PyCodecInfo()
    {
        Type.SetAttr("_is_text_encoding", true);
        Type.SetAttr("__base__", PyType.Get("tuple"));
        Type.SetAttr("__bases__", new PyTuple([PyType.Get("tuple")]));
    }

    internal PyCodecInfo(object? encode, object? decode, object? reader, object? writer, object? encoder,
        object? decoder, object? name, object? text) : base([encode, decode, reader, writer])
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
        return new PyCodecInfo(a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]);
    }

    internal object? Attribute(string name)
    {
        if (name == "__class__") return Type;
        if (name == "__dict__") return Fields;
        if (Fields.TryGet(name, out var value)) return value;
        return name switch
        {
            "_is_text_encoding" => Type.GetAttr(name),
            "count" or "index" or "__len__" => PyOps.PrepareMethod(this, name),
            _ => throw new PyAttributeError($"'CodecInfo' object has no attribute '{name}'"),
        };
    }

    internal void Update(string name, object? value, bool remove)
    {
        if (name is "__class__" or "__dict__") throw new PyNotImplementedError("CodecInfo structural attribute change");
        if (!remove) Fields.Set(name, value);
        else if (!Fields.DeleteIfPresent(name)) throw new PyAttributeError($"'CodecInfo' object has no attribute '{name}'");
    }

    internal string Display()
    {
        long id = PyCast.ToInt64(PyOps.CallBuiltin("id", [this], [], []));
        return $"<codecs.CodecInfo object for encoding {PyRepr.Str(Attribute("name"))} at 0x{id:x}>";
    }
}

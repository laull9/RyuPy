// 每个编码族自己的真实设备类型；短名相同不写进全局NativeType短名表。只支持已审定的原生二进制流。
using System.Text;

namespace RyuPy.Runtime;

internal sealed class PyCodecDevice : PyNativeObject
{
    internal enum Role { Reader, Writer, Encoder, Decoder }
    internal readonly PyNativeType Kind;
    private readonly PyCodecSpec codec;
    private readonly Role role;
    private readonly PyIOBinary? stream;
    private readonly PyCodecDecoderState? decoder;
    private readonly StringBuilder readText = new();
    private object? errors;

    internal static PyNativeType Make(PyCodecSpec codec, Role role)
    {
        string name = role switch { Role.Reader => "StreamReader", Role.Writer => "StreamWriter",
            Role.Encoder => "IncrementalEncoder", _ => "IncrementalDecoder" };
        bool needsStream = role is Role.Reader or Role.Writer;
        PyNativeType? kind = null;
        kind = PyNativeType.DefineUnregistered(name, codec.Module, (args, names, values) =>
        {
            var a = needsStream
                ? PyInspectModule.Arguments(name, ["stream","errors"], ["pos","pos"], [null,"strict"], 1, args, names, values)
                : PyInspectModule.Arguments(name, ["errors"], ["pos"], ["strict"], 0, args, names, values);
            if (needsStream && a[0] is not PyIOBinary)
                throw PyCodecSpec.Own(new PyNotImplementedError("native codec stream requires actual binary I/O"));
            return new PyCodecDevice(codec, role, kind!, needsStream ? (PyIOBinary)a[0]! : null, a[^1]);
        }, value => value is PyCodecDevice device && ReferenceEquals(device.Kind, kind));
        return kind;
    }

    private PyCodecDevice(PyCodecSpec codec, Role role, PyNativeType kind, PyIOBinary? stream, object? errors)
    {
        this.codec=codec; this.role=role; Kind=kind; this.stream=stream; this.errors=errors;
        if (role is Role.Reader or Role.Decoder) decoder=new(codec.Kind);
    }

    public override string TypeName => Kind.Name;

    public override object? GetAttr(string name)
    {
        if (name == "__class__") return Kind;
        if (name == "errors") return errors;
        if (name == "stream" && stream is not null) return stream;
        if (stream is not null && (name is "closed" or "close" or "__enter__" or "__exit__"))
            return Lifecycle(stream, name);
        if (name == "reset") return PyNativeFunctions.Create(name, [], [], 0, _ =>
        { decoder?.Reset(); readText.Clear(); return PyNone.Instance; });
        if (role == Role.Reader) return name switch
        {
            "bytebuffer" => decoder!.Save(), "charbuffer" => readText.ToString(),
            "read" => PyNativeFunctions.Create(name, ["size","chars","firstline"], [-1L,-1L,false], 0, a =>
            {
                if (PyOps.Truthy(a[2])) throw PyCodecSpec.Own(new PyNotImplementedError("native codec StreamReader firstline"));
                return Read(Count(a[0]), Count(a[1]));
            }),
            "seek" => PyNativeFunctions.Create(name, ["offset","whence"], [null,0L], 1, a=>
            {
                PyOps.CallMethod(stream, "seek", [Count(a[0]),Count(a[1])], [], []);
                decoder!.Reset(); readText.Clear();return PyNone.Instance;
            }),
            _ => throw Missing(name),
        };
        if (role == Role.Writer) return name switch
        {
            "write" => PyNativeFunctions.Create(name, ["object"], [null], 1, a =>
            { PyOps.CallMethod(stream, "write", [codec.Encode(a[0],errors).Bytes], [], []); return PyNone.Instance; }),
            _ => throw Missing(name),
        };
        return name switch
        {
            "getstate" => PyNativeFunctions.Create(name, [], [], 0, _ =>
                decoder is null ? 0L : new PyTuple([decoder.Save(),0L])),
            "setstate" => PyNativeFunctions.Create(name, ["state"], [null], 1, a =>
            {
                // 无状态编码器/单字节解码器的基类setstate为空操作；UTF8只接受真实bytes快照。
                if (decoder is not null && codec.Kind == PyCodecKind.Utf8)
                {
                    if (a[0] is not PyTuple { Items: [PyBytes prefix, var flag] } || !PyInt.IsInt(flag))
                        throw PyCodecSpec.Own(new PyNotImplementedError("native codec external decoder state"));
                    decoder.Restore(prefix);
                }
                return PyNone.Instance;
            }),
            "decode" when role == Role.Decoder => PyNativeFunctions.Create(name, ["input","final"], [null,false], 1,
                a => decoder!.Decode(a[0],codec.Kind != PyCodecKind.Utf8 || PyOps.Truthy(a[1]),codec.ErrorName(errors,false))),
            "encode" when role == Role.Encoder => PyNativeFunctions.Create(name, ["input","final"], [null,false], 1,
                a => codec.Encode(a[0],errors).Bytes),
            _ => throw Missing(name),
        };
    }

    // codec流借用真实BytesIO，关闭状态/绑定都来自同一底层对象；不泛化动态属性转发。
    private object? Lifecycle(PyIOBinary binary, string name)
    {
        if (!binary.HasMemoryCloseBinding)
            throw PyCodecSpec.Own(new PyNotImplementedError("native codec lifecycle requires actual BytesIO"));
        return name switch
        {
            "closed" => binary.Closed, "close" => binary.GetAttr(name),
            "__enter__" => PyNativeFunctions.Create(name, [], [], 0, _ => this),
            "__exit__" => PyNativeFunctions.Create(name, ["type", "value", "tb"], [null, null, null], 3,
                _ => { binary.Close(); return PyNone.Instance; }),
            _ => throw Missing(name),
        };
    }

    public override void SetAttr(string name, object? value)
    {
        if (name == "errors") { errors = value; return; }
        throw PyCodecSpec.Own(new PyNotImplementedError("native codec device attribute mutation: " + name));
    }

    // 旧已验StreamReader语义：size是每次底层字节请求，chars是最大码点；EOF并非final=True。
    private string Read(long size, long chars)
    {
        long limit = chars < 0 ? size : chars;
        long count = PyText.Length(readText.ToString());
        while (limit < 0 || count < limit)
        {
            object? input = PyOps.CallMethod(stream, "read", size < 0 ? [] : [size], [], []);
            if (input is not PyBytes bytes) throw PyCodecSpec.Own(new PyTypeError("expected binary stream"));
            string chunk = decoder!.Decode(bytes, false, codec.ErrorName(errors,false));
            readText.Append(chunk);
            count += PyText.Length(chunk);
            if (bytes.Count == 0) break;
        }
        string buffer = readText.ToString();
        int end = limit < 0 || count <= limit ? buffer.Length : PyText.OffsetOf(buffer,limit);
        string result = buffer[..end];
        readText.Remove(0,end);
        return result;
    }

    private static long Count(object? input) => PyInt.IsInt(input) ? PyIO.Index(input)
        : throw PyCodecSpec.Own(new PyNotImplementedError("native codec stream size requires integer"));
}

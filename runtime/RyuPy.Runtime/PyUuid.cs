// 仅双开关启用的 UUID 值协议，不代理系统节点或其他生成器。
#if NATIVE_UUID_VALUES
using System;
using System.Numerics;
using System.Security.Cryptography;

namespace RyuPy.Runtime;

// 按 CPython 3.12.13 的值协议验收；不能将此子集视为整个标准库模块。
internal static class PyUuid
{
    private const string Ncs = "reserved for NCS compatibility", Rfc = "specified in RFC 4122",
        Ms = "reserved for Microsoft compatibility", Future = "reserved for future definition";
    private static readonly int[] Widths = [32, 16, 16, 8, 8, 48];
    private static readonly object DefaultSafe = new();

    // 实例和模块都持有同一类型，不能按可变的模块属性或全局短名重新查找。
    private static readonly PyNativeType UuidType = CreateType();

    private static PyNativeType CreateType()
    {
        var init = PyNativeFunctions.Create("UUID.__init__",
            ["hex", "bytes", "bytes_le", "fields", "int", "version", "is_safe"],
            [null, null, null, null, null, null, DefaultSafe], 0, Parse,
            ["pos", "pos", "pos", "pos", "pos", "pos", "kwonly"]);
        return new PyNativeType("UUID", "uuid", init.Invoke, static v => v is Value);
    }

    internal static void Register()
    {
        PyModules.RegisterNative("uuid", new(StringComparer.Ordinal)
        {
            ["UUID"] = UuidType, ["uuid4"] = PyNativeFunctions.Create("uuid4", [], [], 0, _ => NewV4()),
            ["RESERVED_NCS"] = Ncs, ["RFC_4122"] = Rfc, ["RESERVED_MICROSOFT"] = Ms, ["RESERVED_FUTURE"] = Future,
            ["NAMESPACE_DNS"] = new Value(Guid.Parse("6ba7b810-9dad-11d1-80b4-00c04fd430c8")),
            ["NAMESPACE_URL"] = new Value(Guid.Parse("6ba7b811-9dad-11d1-80b4-00c04fd430c8")),
            ["NAMESPACE_OID"] = new Value(Guid.Parse("6ba7b812-9dad-11d1-80b4-00c04fd430c8")),
            ["NAMESPACE_X500"] = new Value(Guid.Parse("6ba7b814-9dad-11d1-80b4-00c04fd430c8")),
        });
    }

    private static Value NewV4()
    {
        Span<byte> bytes = stackalloc byte[16];
        // 随机源失败直接传播；只改版本与变体的 6 位。
        RandomNumberGenerator.Fill(bytes);
        SetVersion(bytes, 4);
        return new Value(new Guid(bytes, bigEndian: true));
    }

    private static void SetVersion(Span<byte> bytes, int version)
    {
        bytes[6] = (byte)((bytes[6] & 0x0f) | (version << 4));
        bytes[8] = (byte)((bytes[8] & 0x3f) | 0x80);
    }

    private static BigInteger Integer(object? value) => value switch
    {
        long v => v, int v => v, BigInteger v => v, bool v => v ? 1 : 0,
        _ => throw new PyTypeError($"'<=' not supported between instances of 'int' and '{PyRepr.TypeName(value)}'"),
    };

    private static Guid FromInteger(BigInteger number)
    {
        if (number.Sign < 0 || number >= BigInteger.One << 128)
            throw new PyValueError("int is out of range (need a 128-bit value)");
        Span<byte> bytes = stackalloc byte[16];
        bytes.Clear();
        if (!number.TryWriteBytes(bytes, out _, isUnsigned: true, isBigEndian: false))
            throw new PyValueError("int is out of range (need a 128-bit value)");
        bytes.Reverse();
        return new Guid(bytes, bigEndian: true);
    }

    private static Guid FromHex(object? hex)
    {
        if (hex is not string text)
            throw new PyAttributeError($"'{PyRepr.TypeName(hex)}' object has no attribute 'replace'");
        text = text.Replace("urn:", "").Replace("uuid:", "").Trim('{', '}').Replace("-", "");
        if (text.Length != 32) throw new PyValueError("badly formed hexadecimal UUID string");
        return FromInteger(Integer(PyOps.CallBuiltin("int", [text, 16L], [], [])));
    }

    private static Guid FromBytes(object? input, bool little)
    {
        var length = Integer(PyOps.CallBuiltin("len", [input], [], []));
        if (length != 16)
            throw new PyValueError(little ? "bytes_le is not a 16-char string" : "bytes is not a 16-char string");
        // bytes_le 只交换前三个字段；CPython 在类型断言前已对错误输入切片。
        if (little && input is not PyBytes)
        {
            object Slice(long start, object stop, long step) =>
                PyOps.GetItem(input, new PySlice(start, stop, step))!;
            object swapped = PyOps.Binary(PyOps.Add, Slice(3, PyNone.Instance, -1), Slice(5, 3L, -1));
            swapped = PyOps.Binary(PyOps.Add, swapped, Slice(7, 5L, -1));
            return FromBytes(PyOps.Binary(PyOps.Add, swapped, Slice(8, PyNone.Instance, 1)), false);
        }
        if (input is not PyBytes b) throw new PyAssertionError(PyOps.ReprValue(input));
        return new Guid(b.Span, bigEndian: !little);
    }

    private static Guid FromFields(object? fields)
    {
        object?[] parts = fields switch
        {
            PyTuple t => t.Items,
            PyList list => [.. list.Items],
            _ => throw new PyNotImplementedError("UUID fields require a tuple or list"),
        };
        if (parts.Length != 6) throw new PyValueError("fields is not a 6-tuple");
        BigInteger number = 0;
        for (int i = 0; i < Widths.Length; i++)
        {
            int width = Widths[i];
            BigInteger p = Integer(parts[i]);
            if (p.Sign < 0 || p >= BigInteger.One << width)
                throw new PyValueError($"field {i+1} out of range (need a {width}-bit value)");
            number = (number << width) | p;
        }
        return FromInteger(number);
    }

    private static object Parse(object?[] args)
    {
        int param = -1;
        for (int i = 0; i < 5; i++)
        {
            if (args[i] is null or PyNone) continue;
            if (param >= 0) throw InvalidInputs();
            param = i;
        }
        Guid id = param switch
        {
            0 => FromHex(args[0]), 1 => FromBytes(args[1], false), 2 => FromBytes(args[2], true),
            3 => FromFields(args[3]), 4 => FromInteger(Integer(args[4])), _ => throw InvalidInputs(),
        };
        if (args[5] is not (null or PyNone))
        {
            var v = Integer(args[5]);
            if (v < 1 || v > 5) throw new PyValueError("illegal version number");
            var bytes = id.ToByteArray(bigEndian: true);
            SetVersion(bytes, (int)v);
            id = new Guid(bytes, bigEndian: true);
        }
        if (!ReferenceEquals(args[6], DefaultSafe))
            throw new PyNotImplementedError("explicit UUID is_safe requires SafeUUID");
        // 未覆盖版本的 int 输入由对象直接持有，访问属性时也不能反复装箱。
        return new Value(id, param == 4 && args[5] is (null or PyNone) ? args[4] : null);
    }

    private static PyTypeError InvalidInputs() => new("one of the hex, bytes, bytes_le, fields, or int arguments must be given");

    private sealed class Value : PyNativeObject
    {
        private readonly Guid id;
        private readonly BigInteger number;
        private readonly object Int;
        internal Value(Guid id, object? original = null)
        {
            this.id = id;
            number = new BigInteger(id.ToByteArray(bigEndian: true), isUnsigned: true, isBigEndian: true);
            Int = original ?? (number <= long.MaxValue ? (object)(long)number : number);
        }
        private long Bits(int shift, int width) => (long)((number >> shift) & ((BigInteger.One << width) - 1));
        private string Variant => Bits(61, 3) switch { < 4 => Ncs, < 6 => Rfc, 6 => Ms, _ => Future };
        public override string TypeName => "UUID";
        public override string PythonStr() => id.ToString("D");
        public override string PythonRepr() => $"UUID('{PythonStr()}')";
        public override void SetAttr(string name, object? value) => throw new PyTypeError("UUID objects are immutable");
        public override object? GetAttr(string name) => name switch
        {
            "__class__" => UuidType,
            "int" => Int, "hex" => id.ToString("N"), "urn" => "urn:uuid:" + PythonStr(),
            "bytes" => new PyBytes(id.ToByteArray(bigEndian: true)),
            "bytes_le" => new PyBytes(id.ToByteArray(bigEndian: false)),
            "variant" => Variant, "version" => Variant == Rfc ? Bits(76, 4) : PyNone.Instance,
            "fields" => new PyTuple([Bits(96,32), Bits(80,16), Bits(64,16), Bits(56,8), Bits(48,8), Bits(0,48)]),
            "time_low" => Bits(96,32), "time_mid" => Bits(80,16), "time_hi_version" => Bits(64,16),
            "clock_seq_hi_variant" => Bits(56,8), "clock_seq_low" => Bits(48,8), "node" => Bits(0,48),
            "clock_seq" => Bits(48,14), "time" => (Bits(64,12)<<48) | (Bits(80,16)<<32) | Bits(96,32),
            "__hash__" => PyNativeFunctions.Create(name, [], [], 0, _ => PyHash.Of(Int)),
            "__int__" => PyNativeFunctions.Create(name, [], [], 0, _ => Int),
            "__eq__" or "__ne__" or "__lt__" or "__le__" or "__gt__" or "__ge__" =>
                PyNativeFunctions.Create(name, ["other"], [null], 1, a => Compare(name, a[0])),
            "is_safe" => throw new PyNotImplementedError("SafeUUID is not implemented"),
            _ => throw Missing(name),
        };
        private object Compare(string name, object? other)
        {
            if (other is not Value v) return PyNotImplemented.Instance;
            int cmp = number.CompareTo(v.number);
            return name switch
            {
                "__eq__" => cmp == 0, "__ne__" => cmp != 0, "__lt__" => cmp < 0,
                "__le__" => cmp <= 0, "__gt__" => cmp > 0, _ => cmp >= 0,
            };
        }
    }
}
#endif

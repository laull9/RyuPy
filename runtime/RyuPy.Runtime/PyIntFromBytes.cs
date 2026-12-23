// 有限原生整数类方法。直接调用、保存方法、实例访问均固定真实接收类；不走字符串编码或 bytes(n)。
using System;
using System.Collections.Generic;
using System.Numerics;
using System.Runtime.InteropServices;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    internal static bool IsByteIntegerRoot(PyType type) =>
        ReferenceEquals(type, PyType.Get("int")) || ReferenceEquals(type, PyType.Get("bool"));

    internal static bool IsByteIntegerOwner(object? owner) => owner switch
    {
        PyType type => IsByteIntegerRoot(type),
#if NATIVE_INT_SUBCLASS
        PyIntSubclass => true,
#endif
        _ => false,
    };

    internal static PyBuiltinMethod BindIntFromBytes(object owner)
    {
        if (!IsByteIntegerOwner(owner))
            throw ByteError(new PyNotImplementedError("unverified integer class receiver"));
        return new PyBuiltinMethod(owner, "from_bytes", IntFromBytes);
    }

    private static PyBaseException ByteError(PyBaseException error) => (PyBaseException)PyErrors.PrepareRaise(error);

    // 当前项目固定基线 3.12；3.9 缺省 byteorder 的不同语义由测试单列，不探测宿主解释器。
    private static object? IntFromBytes(object owner, string method, object?[] args, string[] names, object?[] values)
    {
        if (names.Length != values.Length) throw ByteError(new PyTypeError("invalid from_bytes() keyword arguments"));
        long total = (long)args.Length + names.Length;
        if (total > 3) throw ByteError(new PyTypeError($"from_bytes() takes at most 3 arguments ({total} given)"));
        if (args.Length > 2) throw ByteError(new PyTypeError("from_bytes() takes at most 2 positional arguments (3 given)"));
        int input = Array.IndexOf(names, "bytes");
        int order = Array.IndexOf(names, "byteorder");
        int sign = Array.IndexOf(names, "signed");
        if (args.Length == 0 && input < 0)
            throw ByteError(new PyTypeError("from_bytes() missing required argument 'bytes' (pos 1)"));
        if (args.Length >= 1 && input >= 0)
            throw ByteError(new PyTypeError("argument for from_bytes() given by name ('bytes') and position (1)"));
        if (args.Length == 2 && order >= 0)
            throw ByteError(new PyTypeError("argument for from_bytes() given by name ('byteorder') and position (2)"));
        for (int i = 0; i < names.Length; ++i)
            if (i != input && i != order && i != sign)
                throw ByteError(new PyTypeError($"'{names[i]}' is an invalid keyword argument for from_bytes()"));
        object? source = args.Length > 0 ? args[0] : values[input];
        object? raw = args.Length == 2 ? args[1] : order >= 0 ? values[order] : "big";
        if (!PyStringLayout.TryGet(raw, out string endian))
        {
            string typeName = raw is null or PyNone ? "None" : PyRepr.TypeName(raw);
            throw ByteError(new PyTypeError($"from_bytes() argument 'byteorder' must be str, not {typeName}"));
        }
        // 类型错误先于 signed 真值；拼写校验、可变 buffer 读取均在其后，避免覆盖回调副作用。
        bool signed = sign >= 0 && IntBytesSigned(values[sign]);
        if (endian is not ("big" or "little"))
            throw ByteError(new PyValueError("byteorder must be either 'little' or 'big'"));
        BigInteger result = ReadByteInteger(source, !signed, endian == "big");
        if (ReferenceEquals(owner, PyType.Get("bool"))) return !result.IsZero;
        object value = result >= long.MinValue && result <= long.MaxValue ? PyInt.Box((long)result) : result;
#if NATIVE_INT_SUBCLASS
        if (owner is PyIntSubclass derived) return derived.Invoke([value], [], []);
#endif
        return value;
    }

    private static bool IntBytesSigned(object? value)
    {
        RejectForeignByteProtocol(value);
        if (value is PyInstance instance
            && (instance.Class.TryLookup("__bool__", out _, out var raw)
                || instance.Class.TryLookup("__len__", out _, out raw))
            && (raw is PyProperty || raw is PyInstance desc && desc.Class.TryLookup("__get__", out _, out _)))
            throw ByteError(new PyNotImplementedError("custom signed truth descriptor"));
        return Truthy(value);
    }

    private static void RejectForeignByteProtocol(object? value)
    {
        if (value is IPyForeignObject or PyInstance { ForeignInstance: not null })
            throw ByteError(new PyNotImplementedError("foreign int.from_bytes protocol"));
    }

    private static BigInteger ReadByteInteger(object? source, bool unsigned, bool big)
    {
        if (source is PyBytes or PyByteArray or PyMemoryView)
            return new BigInteger(PyBinaryBuffer.Read(source), unsigned, big);
        if (source is PyInstanceIterator adapter) source = adapter.Instance;
        RejectForeignByteProtocol(source);
        // 复用既有“源迭代器 → 源长度提示 → 逐项 next”协议；不先穷尽、也不询问返回迭代器的提示。
        if (ListExtendCall(source, "__bytes__", [], out object? buffer))
        {
            if (buffer is PyBytes bytes) return new BigInteger(bytes.Span, unsigned, big);
            throw ByteError(new PyTypeError($"__bytes__ returned non-bytes (type {PyRepr.TypeName(buffer)})"));
        }
        if (source is string or PyStringInstance) throw CannotReadBytes(source);
        IPyIterator iterator;
        try { iterator = ListExtendIterator(source); }
        catch (PyTypeError) { throw CannotReadBytes(source); }
        var collected = new List<byte>((int)Math.Min(4096, ListExtendHint(source)));
        while (ListExtendNext(iterator, out object? item)) collected.Add(IntByte(item));
        return new BigInteger(CollectionsMarshal.AsSpan(collected), unsigned, big);
    }

    private static PyBaseException CannotReadBytes(object? source) =>
        ByteError(new PyTypeError($"cannot convert '{PyRepr.TypeName(source)}' object to bytes"));

    private static byte IntByte(object? value)
    {
#if NATIVE_INT_SUBCLASS
        if (value is PyIntSubclass.Value item) value = item.Exact();
#endif
        if (!PyInt.IsInt(value))
        {
            RejectForeignByteProtocol(value);
            string type = PyRepr.TypeName(value);
            if (!ListExtendCall(value, "__index__", [], out value))
                throw ByteError(new PyTypeError($"'{type}' object cannot be interpreted as an integer"));
            if (value is bool) PyWarnings.IndexReturnedStrictSubclass("bool");
#if NATIVE_INT_SUBCLASS
            if (value is PyIntSubclass.Value derived)
            {
                PyWarnings.IndexReturnedStrictSubclass(derived.TypeName);
                value = derived.Exact();
            }
#endif
            if (!PyInt.IsInt(value))
                throw ByteError(new PyTypeError($"__index__ returned non-int (type {PyRepr.TypeName(value)})"));
        }
        if (PyInt.TryI64(value!, out long number))
        {
            if (number >= 0 && number <= 255) return (byte)number;
        }
        else if (value is BigInteger big && big >= 0 && big <= 255) return (byte)big;
        throw ByteError(new PyValueError("bytes must be in range(0, 256)"));
    }
}

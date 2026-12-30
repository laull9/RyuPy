using System;
using System.Numerics;

namespace RyuPy.Runtime;

/// <summary>下标读取入口：容器协议与有限泛型类型订阅共用MIR入口，写入/删除仍在集合操作模块。</summary>
public static partial class PyOps
{
    /// <summary><c>obj[key]</c>。</summary>
    /// <param name="obj">容器。</param>
    /// <param name="key">下标或键。</param>
    public static object? GetItem(object? obj, object? key) => obj switch
    {
        IPyForeignObject foreign => foreign.Item(key),
        PyInstance { ForeignInstance: { } foreignDerived } => foreignDerived.Item(key),
        PyClass { IsTypingGenericRoot: true } => PyTypingGeneric.Subscribe(key),
        PyClass { IsTypingGenericFamily: true } => throw PyTypingGeneric.Unsupported("user Generic class subscription is not supported yet"),
        PyClass cls when PyEnum.IsEnumClass(cls) => PyEnum.GetItem(cls, key),
        PyClass cls when cls.IsTypingIoFamily => PyTypingIo.Subscribe(cls, key),
        PyType type when type.Name is "list" or "dict" or "tuple" or "set" or "frozenset" => PyTyping.SubscribeNative(type, key),
        PyNativeType type when ReferenceEquals(type, PyOrderedDict.Type) => throw PyOrderedDict.Unsupported("type subscription"),
        PyClass type when PyAbc.IsContextRoot(type) => PyAbc.SubscribeContext(key),
        PyClass type when PyAbc.IsAbc(type) => PyTyping.SubscribeNative(type, key),
        PyList list => list.GetItem(key!),
        PyTuple tuple => tuple.GetItem(key!),
        PyRange range when key is bool or int or long or BigInteger => RangeIntegerItem(range, key!),
        PyDict dict => dict.Get(key),
        string text => GetString(text, key),
        PyListInstance list => PyListProtocols.Item(list, key),
        PyDictInstance dict => PyDictSubclassDispatch.Item(dict, key),
        PyStringInstance text => PyStringProtocols.Item(text, key),
        PyBytes bytes => key is PySlice slice ? bytes.GetSlice(slice) : bytes.GetItem(ToIndex(key, "bytes")),
        PyByteArray array => key is PySlice slice2
            ? array.GetSlice(slice2)
            : array.GetItem(ToIndex(key, "bytearray")),
        _ when TrySubscriptionSpecial(obj, "__getitem__", key, out object? item) => item,
        // 只准备本入口自造的错误，__getitem__正文的异常由原调用路径原样传播。
        _ => throw (PyTypeError)PyErrors.PrepareRaise(
            new PyTypeError($"'{PyRepr.TypeName(obj)}' object is not subscriptable")),
    };

    // 仅真实 range 与原生整数键；不经过 Py_ssize_t 长度、用户索引协议或切片。
    private static object RangeIntegerItem(PyRange range, object key)
    {
        if (range.IsEmpty) throw RangeIndexError();
        Int128 step = range.Step;
        Int128 span = step > 0 ? (Int128)range.Stop - range.Start : (Int128)range.Start - range.Stop;
        Int128 stride = step > 0 ? step : -step;
        Int128 count = 1 + (span - 1) / stride;
        Int128 index = key switch
        {
            bool b => b ? 1 : 0,
            int i => i,
            long l => l,
            BigInteger big when big >= -(BigInteger)count && big < (BigInteger)count => (Int128)big,
            _ => throw RangeIndexError(),
        };
        if (index < 0) index += count;
        if (index < 0 || index >= count) throw RangeIndexError();
        return PyInt.Box(checked((long)((Int128)range.Start + index * step)));
    }

    private static PyIndexError RangeIndexError() => (PyIndexError)PyErrors.PrepareRaise(
        new PyIndexError("range object index out of range"));
}

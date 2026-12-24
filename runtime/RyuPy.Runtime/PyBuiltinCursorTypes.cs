// 真实密闭内建游标载体的原驻留类型身份；不准入用户包装、foreign或任意短名。
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal static class PyBuiltinCursorTypes
{
    internal static readonly PyType List = PyType.Get("list_iterator");
    internal static readonly PyType Tuple = PyType.Get("tuple_iterator");
    internal static readonly PyType DictKeys = PyType.Get("dict_keyiterator");
    internal static readonly PyType DictValues = PyType.Get("dict_valueiterator");
    internal static readonly PyType DictItems = PyType.Get("dict_itemiterator");
    internal static readonly PyType String = PyType.Get("str_iterator");
    internal static readonly PyType Bytes = PyType.Get("bytes_iterator");
    internal static readonly PyType ByteArray = PyType.Get("bytearray_iterator");
    internal static readonly PyType FrozenSet = PyType.Get("set_iterator");
    // 这些原来由具体CLR类名生成真实驻留对象；保留旧命名/不同载体之间的身份边界。
    internal static readonly PyType Set = PyType.Get(nameof(PySetIterator));
    internal static readonly PyType Range = PyType.Get(nameof(PyRangeIter));
    internal static readonly PyType DictLayout = PyType.Get(nameof(PyDictLayoutIterator));
    internal static readonly PyType Enumerate = PyType.Get(nameof(PyEnumerateIter));
    internal static readonly PyType Zip = PyType.Get(nameof(PyZipIter));

    private static readonly HashSet<PyType> Types = new(ReferenceEqualityComparer.Instance)
    {
        List, Tuple, DictKeys, DictValues, DictItems, String, Bytes, ByteArray, FrozenSet,
        Set, Range, DictLayout, Enumerate, Zip,
    };

    internal static bool Contains(PyType type) => Types.Contains(type);
}

"""只在临时 D 的 PyHash.cs 合并键域与普通值的重复精确形状判据。"""
EDITS = [
    ("    public static long Of(object? value)\n    {",
     "    public static long Of(object? value) => HashCore(value, key: false);\n\n    // 精确 long、string 与根 tuple 的证据只取一次，其它键保留原 canonical 逻辑。\n    [MethodImpl(MethodImplOptions.AggressiveInlining)]\n    internal static long HashCore(object? value, bool key)\n    {"),
    ("        return GeneralHash(value);",
     "        if (key && !PyKeyComparer.IsNativeKey(value)) return Of(PyForeignScalarKey.Canonical(value));\n        return GeneralHash(value);"),
    ("    public static bool Equal(object? a, object? b)\n    {",
     "    public static bool Equal(object? a, object? b) => EqualCore(a, b, key: false);\n\n    // 字典身份快判仍由外层处理。tuple 成员继续走普通 Equal，不把 foreign 键规则递归传播。\n    [MethodImpl(MethodImplOptions.AggressiveInlining)]\n    internal static bool EqualCore(object? a, object? b, bool key)\n    {"),
    ("        return GeneralEqual(a, b);",
     "        if (key && !(PyKeyComparer.IsNativeKey(a) && PyKeyComparer.IsNativeKey(b)))\n            return PyForeignScalarKey.Equal(a, b);\n        return GeneralEqual(a, b);"),
    ("        ReferenceEquals(x, y) || (IsNativeKey(x) && IsNativeKey(y)\n            ? PyHash.Equal(x, y) : PyForeignScalarKey.Equal(x, y));",
     "        ReferenceEquals(x, y) || PyHash.EqualCore(x, y, key: true);"),
    ("    private static bool IsNativeKey(object? key) =>",
     "    internal static bool IsNativeKey(object? key) =>"),
    ("        long hash = PyHash.Of(IsNativeKey(obj) ? obj : PyForeignScalarKey.Canonical(obj));",
     "        long hash = PyHash.HashCore(obj, key: true);"),
]


def apply(path):
    src = path.read_text()
    for anchor, edit in EDITS:
        if src.count(anchor) != 1:
            raise ValueError(anchor)
        src = src.replace(anchor, edit)
    path.write_text(src)

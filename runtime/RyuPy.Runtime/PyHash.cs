using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

/// <summary>
/// Python 的相等性与哈希规则。
/// </summary>
/// <remarks>
/// 单独成文件的原因：字典、集合、<c>list.index/count/remove</c>、<c>in</c> 判定都依赖同一套
/// 规则，任何一处走样都会表现为「同一个键在字典里查不到」这类很难查的 bug。
///
/// 规则要点：
/// <list type="bullet">
/// <item><c>True == 1 == 1.0</c>，且三者哈希相同（CPython 里 <c>hash(True) == hash(1)</c>）；</item>
/// <item>数值与字符串按值比较，其余内置容器按内容比较；</item>
/// <item>只有「不可变」的对象可哈希：list / dict / set / bytearray 抛 <c>TypeError</c>；</item>
/// <item>NaN 不等于自身；字典 / 集合查询按身份命中同一个 nan 对象。</item>
/// </list>
/// </remarks>
/// <remarks>
/// 身份判断的位置是刻意的：Python 里 <c>nan == nan</c> 为 False，但 <c>nan in [nan]</c>、
/// <c>d[nan]</c>（同一个对象）为 True——前者走 <c>PyObject_RichCompare</c>，后者走带指针快判的
/// <c>PyObject_RichCompareBool</c>。因此 <see cref="Equal"/> 不含身份兜底，而
/// <see cref="PyKeyComparer"/> 有，两边不能合并。
/// </remarks>
public static partial class PyHash
{
    /// <summary>字符串哈希缓存的启用阈值（字符数）。</summary>
    private const int StringHashCacheThreshold = 32;

    /// <summary>
    /// 字符串 → 已算好的哈希。用弱表，避免把长字符串键永久钉在内存里。
    /// </summary>
    private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<
        string,
        System.Runtime.CompilerServices.StrongBox<long>
    > StringHashes = new();

    /// <summary>计算 Python 哈希值。</summary>
    /// <param name="value">任意值。</param>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static long Of(object? value) => HashCore(value, key: false);

    // 精确 long、string 与根 tuple 的证据只取一次，其它键保留原 canonical 逻辑。
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    internal static long HashCore(object? value, bool key)
    {
        // 精确内建值不可能提供 foreign 协议；把大分派留给冷路。tuple 内每项仍递归求值。
        if (value is long integer) return IntegerValueHash(integer);
        if (value is string text) return StringHash(text);
        if (value?.GetType() == typeof(PyTuple)) return TupleHash((PyTuple)value);
        if (key && !PyKeyComparer.IsNativeKey(value)) return Of(PyForeignScalarKey.Canonical(value));
        return GeneralHash(value);
    }

    private static long GeneralHash(object? value) => value switch
    {
#if NATIVE_INT_SUBCLASS
        PyIntSubclass.Value integer => Of(integer.Exact()),
#endif
        IPyForeignObject foreign => foreign.Hash(),
        PyInstance { ForeignInstance: { } foreignDerived } => foreignDerived.Hash(),
        null or PyNone => 0x1F2A3B4C5D6E7F80L,
        // bool 与 int 的哈希必须一致：hash(True) == hash(1)
        bool b => b ? 1 : 0,
        int i => NormalizeHashSentinel(i),
        BigInteger big => BigIntegerHash(big),
        PyComplex z => NormalizeHashSentinel(unchecked(DoubleHash(z.Real) + 1000003L * DoubleHash(z.Imag))),
        double d => DoubleHash(d),
        PyStringInstance s => StringHash(s.Value),
        PyTuple tuple => TupleHash(tuple),
        PySlice slice => slice.ContentHash(),
        PyFrozenSet frozen => SetHash(frozen),
        PyBytes bytes => BytesHash(bytes),
        PyBuiltinMethod method => method.IdentityHash(),
        PySliceMembers.Method method => method.IdentityHash(),
        PyExceptionInitializer.Method initializer => initializer.IdentityHash(),
        PyInstance member when PyEnum.IsMember(member) => PyEnum.MemberHash(member),
        PyCell => throw Unhashable("cell"),
        PyList => throw Unhashable("list"),
        PyListInstance list => throw PyListLayout.Own(new PyTypeError($"unhashable type: '{list.Class.Name}'")),
        PyDict => throw Unhashable("dict"),
        PyDictView { UseLayoutProtocol: true } view when view.Kind != PyDictViewKind.Values
            => throw PyDictLayout.Own(new PyTypeError($"unhashable type: '{PyRepr.TypeName(view)}'")),
        PyDictInstance dict => throw PyDictLayout.Own(new PyTypeError($"unhashable type: '{dict.Class.Name}'")),
        PyOrderedDict => throw Unhashable("collections.OrderedDict"),
        PyOrderedDictView odView when odView.Kind != PyDictViewKind.Values => throw Unhashable(odView.TypeName),
        IPyNativeMapping or PyWeakKeyDictionary or PyDeque => throw Unhashable(PyRepr.TypeName(value)),
        PySet => throw Unhashable("set"),
        PyByteArray => throw Unhashable("bytearray"),
        // 普通对象：有 __hash__ 就用它，否则按身份哈希（与 CPython 默认一致）。
        _ => CustomHash(value)
            ?? System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(value),
    };

    // 两个不可重绑的捕获字段决定本地键身份；热调用不缓存位或申请辅助表。不要按类版本、
    // 函数字典、__hash__ 或未来的 schema 元数据选择哈希，以免插入后键值漂移。
    internal static bool HasCompiledMethodKey(PyBoundMethod method) => method.Target is PyFunction
        && (method.Self is PyClass || method.Self is PyInstance { ForeignInstance: null } item && item.GetType() == typeof(PyInstance));

    /// <summary>调用用户 `__hash__`；没有定义时返回 <c>null</c>。</summary>
    private static long? CustomHash(object? value)
    {
        if (value is PyInstance instance && instance.Class.HasOrdinaryHashSlots)
            return OrdinaryHash(instance);
        if (!PyObject.TryMethod(value, "__hash__", [], out object? result))
        {
            // 普通绑定方法的受信函数是精确身份键。接收者取对象身份，禁止回调其 __hash__。
            if (value is PyBoundMethod method && HasCompiledMethodKey(method))
                return NormalizeHashSentinel(RuntimeHelpers.GetHashCode(method.Self!) ^ RuntimeHelpers.GetHashCode(method.Target!));
            return null;
        }
        return UserHashResult(result);
    }

    /// <summary>该值能否作为字典键 / 集合元素。</summary>
    /// <param name="value">任意值。</param>
    public static bool IsHashable(object? value) =>
        // 这里与原判定一样只检查外层；不可哈希的 tuple 成员由实际求哈希时按顺序报错。
        value is long or string
        || value?.GetType() == typeof(PyTuple)
        || (value is not (PyCell or PyList or PyListInstance or PyDict or PyDictInstance or PySet or PyByteArray
            or IPyNativeMapping or PyWeakKeyDictionary or PyDeque or PyOrderedDict)
            && value is not PyOrderedDictView { Kind: not PyDictViewKind.Values }
            && value is not PyDictView { UseLayoutProtocol: true, Kind: not PyDictViewKind.Values });

    /// <summary>Python 的 <c>==</c>。</summary>
    /// <param name="a">左操作数。</param>
    /// <param name="b">右操作数。</param>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static bool Equal(object? a, object? b) => EqualCore(a, b, key: false);

    // 字典身份快判仍由外层处理。tuple 成员继续走普通 Equal，不把 foreign 键规则递归传播。
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    internal static bool EqualCore(object? a, object? b, bool key)
    {
        // 双方都精确匹配才能跳过外部对象、元数据与用户协议；混合比较仍按原序分派。
        if (a is long x && b is long y) return x == y;
        if (a is string left && b is string right) return PyUnicodePoints.Equal(left, right);
        if (a?.GetType() == typeof(PyTuple) && b?.GetType() == typeof(PyTuple))
            return ReferenceEquals(a, b) || ExactTupleEqual(((PyTuple)a).Items, ((PyTuple)b).Items);
        if (key && !(PyKeyComparer.IsNativeKey(a) && PyKeyComparer.IsNativeKey(b)))
            return PyForeignScalarKey.Equal(a, b);
        return GeneralEqual(a, b);
    }

    private static bool GeneralEqual(object? a, object? b)
    {
#if NATIVE_INT_SUBCLASS
        if (a is not null && b is not null) PyIntSubclass.NormalizePair(ref a, ref b);
#endif
        if (a is IPyForeignObject left) return left.Compare(PyOps.Eq, b, false);
        if (a is PyInstance { ForeignInstance: { } leftDerived }) return leftDerived.Compare(PyOps.Eq, b, false);
        if (b is IPyForeignObject right) return right.Compare(PyOps.Eq, a, true);
        if (b is PyInstance { ForeignInstance: { } rightDerived }) return rightDerived.Compare(PyOps.Eq, a, true);
        // 有限metadata对象不把尚未实现的值比较冒充CLR身份相等。
        if (a is PyEntryPoint or PyEntryPoints || b is PyEntryPoint or PyEntryPoints)
            throw PyDistributionSnapshot.Unsupported("entry point value equality");
        if ((a is PyStringInstance || b is PyStringInstance)
            && PyStringLayout.TryGet(a, out string subleft) && PyStringLayout.TryGet(b, out string subright))
            return PyUnicodePoints.Equal(subleft, subright);
        // 只接已知精确数值，保留另一侧自定义比较的机会。
        if (a is PyComplex x && (b is PyComplex or double || PyInt.IsInt(b))) return x.SameNumber(b);
        if (b is PyComplex y && (a is double || PyInt.IsInt(a))) return y.SameNumber(a);
        // cell 比较消费实际内容，即使同一cell、有NaN或用户比较回调也不能身份短路。
        if (a is PyCell leftCell && b is PyCell rightCell) return PyOps.Truthy(leftCell.Compare(PyOps.Eq, rightCell));
        // NaN 必须排在身份判断之前：即使是同一个 nan 对象，Python 里 nan == nan 也是 False。
        // 字典/集合查询用的身份兜底单独放在 <see cref="PyKeyComparer"/> 里，与 CPython 一致。
        if (a is double na && double.IsNaN(na))
        {
            return false;
        }
        if (b is double nb && double.IsNaN(nb))
        {
            return false;
        }
        if (ReferenceEquals(a, b))
        {
            if (a is PyInstance sameInstance) sameInstance.Class.GuardInheritedGenericProtocol("__eq__");
            return true;
        }
        if (a is PyOrderedDict or PyOrderedDictView || b is PyOrderedDict or PyOrderedDictView)
            return PyOrderedDictComparison.Expression(PyOps.Eq, a, b, expression: false);
        if (a is PyDictView { UseLayoutProtocol: true } || b is PyDictView { UseLayoutProtocol: true })
            return PyDictViewComparisonDispatch.Compare(PyOps.Eq, a, b, expression: false);
        PySlice.GuardMixedComparison(a, b);
        if (a is PySliceMembers.Method sliceMethod && b is PySliceMembers.Method otherSliceMethod)
            return sliceMethod.SameMethod(otherSliceMethod);
        if (a is PyExceptionInitializer.Method initializer && b is PyExceptionInitializer.Method otherInitializer)
            return initializer.SameMethod(otherInitializer);
        // 用户 `__eq__`：先试左侧，再试右侧（与 CPython 的富比较顺序一致）。
        if (PyObject.TryMethod1(a, "__eq__", b, out object? leftResult)
            && leftResult is not PyNotImplemented)
        {
            return PyOps.Truthy(leftResult);
        }
        if (PyObject.TryMethod1(b, "__eq__", a, out object? rightResult)
            && rightResult is not PyNotImplemented)
        {
            return PyOps.Truthy(rightResult);
        }
        if ((a is PyDictInstance || b is PyDictInstance)
            && PyDictLayout.TryGet(a, out _) && PyDictLayout.TryGet(b, out _))
            return PyOps.Truthy(PyDictProtocols.Compare("__eq__", a!, b));
        if ((a is PyListInstance || b is PyListInstance)
            && PyListLayout.TryGet(a, out _) && PyListLayout.TryGet(b, out _))
            return PyOps.Truthy(PyListProtocols.Compare("__eq__", a!, b));
        if (a is null or PyNone || b is null or PyNone)
        {
            return (a is null or PyNone) && (b is null or PyNone);
        }
        // bool 先于数值判断：CLR 里 bool 不继承 long，但 Python 里 True == 1
        if (a is bool ba)
        {
            return b is bool bb ? ba == bb : IsNumber(b) && NumericEqual(ba ? 1 : 0, b);
        }
        if (b is bool bb2)
        {
            return IsNumber(a) && NumericEqual(bb2 ? 1 : 0, a);
        }
        if (a is string sa)
        {
            return b is string sb && string.Equals(sa, sb, StringComparison.Ordinal);
        }
        if (a is PyTuple ta)
        {
            return b is PyTuple tb && SequenceEqual(ta.Items, tb.Items);
        }
        switch (a)
        {
            case PySlice slice:
                return b is PySlice otherSlice && slice.CompareFields(PyOps.Eq, otherSlice);
            case PyBuiltinMethod method:
                return b is PyBuiltinMethod other && method.SameMethod(other);
            case PyBoundMethod leftMethod when b is PyBoundMethod rightMethod
                && HasCompiledMethodKey(leftMethod) && HasCompiledMethodKey(rightMethod):
                // 不比较定义类或函数名字；类/实例字段改绑不能改变逃逸包装已经捕获的身份对。
                return ReferenceEquals(leftMethod.Self, rightMethod.Self) && ReferenceEquals(leftMethod.Target, rightMethod.Target);
            case PyList la:
                return b is PyList lb && SequenceEqual(la.Items, lb.Items);
            case PyDict da:
                return b is PyDict db && DictEqual(da, db);
            case PySet s1:
                return b is PySet s2 && s1.SetEquals(s2);
            case PyFrozenSet f1:
                return b is PyFrozenSet f2 && f1.SetEquals(f2);
            case PyBytes y1:
                return b is PyBytes or PyByteArray && BytesEqual(y1.Bytes, b);
            case PyByteArray y3:
                return b is PyBytes or PyByteArray && BytesEqual(y3.Bytes, b);
        }
        if (IsNumber(a) && IsNumber(b))
        {
            return NumericEqual(a, b);
        }
        return false;
    }

    /// <summary>是否为 Python 数值（bool 也算）。</summary>
    /// <param name="value">任意值。</param>
    public static bool IsNumber(object? value) =>
        value is bool or long or int or BigInteger or double;

    private static bool NumericEqual(object a, object b)
    {
        if (a is double da)
        {
            return b is double db ? da == db : CompareExact(b, da) == 0;
        }
        if (b is double db2)
        {
            return CompareExact(a, db2) == 0;
        }
        // 小整数快路径：绝大多数比较都是两个 long，不需要构造 BigInteger
        if (TryGetI64(a, out long left) && TryGetI64(b, out long right))
        {
            return left == right;
        }
        return PyInt.ToBigInteger(a) == PyInt.ToBigInteger(b);
    }

    /// <summary>把 Python 整数（含 <c>bool</c>）读成 <c>long</c>；超出 i64 时返回 <c>false</c>。</summary>
    private static bool TryGetI64(object value, out long result)
    {
        switch (value)
        {
            case bool b:
                result = b ? 1L : 0L;
                return true;
            case long l:
                result = l;
                return true;
            case int i:
                result = i;
                return true;
            default:
                result = 0;
                return false;
        }
    }

    /// <summary>
    /// 整数与浮点数的精确比较：<c>PyInt.CompareWithDouble</c> 是唯一不会丢精度的入口。
    /// </summary>
    /// <remarks>
    /// 直接把 int 转成 <c>double</c> 再比较会静默出错，例如
    /// <c>9007199254740993 == 9007199254740992.0</c>：两者转 double 后同为 9007199254740992.0，
    /// 会得到 True，而 CPython 是按精确值比较的，结果是 False。NaN 返回非 0（不相等）。
    /// </remarks>
    private static int CompareExact(object integer, double value) =>
        PyInt.CompareWithDouble(PyInt.ToBigInteger(integer), value) ?? -1;

    private static bool SequenceEqual(
        System.Collections.Generic.IReadOnlyList<object?> a,
        System.Collections.Generic.IReadOnlyList<object?> b
    )
    {
        if (a.Count != b.Count)
        {
            return false;
        }
        for (int i = 0; i < a.Count; i++)
        {
            // 容器比较先认同一元素对象；直接nan == nan仍由Equal保持False。
            object? left = a[i], right = b[i];
            if (!ReferenceEquals(left, right) && !Equal(left, right))
            {
                return false;
            }
        }
        return true;
    }

    private static bool DictEqual(PyDict a, PyDict b)
    {
        if (a.Count != b.Count)
        {
            return false;
        }
        foreach (var (key, value) in a.Entries())
        {
            if (!b.TryGet(key, out object? other) || !Equal(value, other))
            {
                return false;
            }
        }
        return true;
    }

    /// <summary>
    /// <c>bytes</c> 与 <c>bytearray</c> 按内容相等（CPython 里跨这两个类型也成立）。
    /// </summary>
    /// <remarks>
    /// 注意它们<em>不可哈希</em>的对象是 bytearray 一侧——用字面量对比可读范围内的值即可，
    /// 不引入哈希概念：<c>{b"a": 1}</c> 合法而 <c>{bytearray(b"a"): 1}</c> 抛 TypeError。
    /// </remarks>
    private static bool BytesEqual(
        System.Collections.Generic.IReadOnlyList<byte> left,
        object right
    )
    {
        byte[] other = right switch
        {
            PyBytes y => y.Bytes,
            PyByteArray buffer => [.. buffer.Bytes],
            _ => [],
        };
        if (left.Count != other.Length)
        {
            return false;
        }
        for (int i = 0; i < left.Count; i++)
        {
            if (left[i] != other[i])
            {
                return false;
            }
        }
        return true;
    }

    private static long StringHash(string text)
    {
        // CPython 的字符串哈希带随机种子（PYTHONHASHSEED）。这里用确定性实现：
        // 只要「相等字符串哈希相同」且分布合理，语义就成立；具体数值不承诺与 CPython 一致。
        //
        // 三个 UTF-16 码元即使全为 0xffff，乘加结果也至多为 65_535_458_745_851_955，
        // 小于 2^61 - 1，可省去取余；四个码元起仍须保留逐步溢出及取余语义。
        switch (text.Length)
        {
            case 0: return FitsSigned(0);
            case 1: return FitsSigned(text[0]);
            case 2: return FitsSigned(text[0] * 1000003L + text[1]);
            case 3: return FitsSigned((text[0] * 1000003L + text[1]) * 1000003L + text[2]);
        }

        // 长字符串作为字典键时会反复哈希；重算一次是 O(n)，在热循环里会退化成
        // 「每次查找都扫一遍键」。为长度达到阈值的字符串缓存结果（字符串不可变，
        // 缓存不需要失效逻辑），短字符串直接重算——填表本身比计算更贵。
        if (text.Length >= StringHashCacheThreshold
            && StringHashes.TryGetValue(text, out StrongBox<long>? cached))
        {
            return cached.Value;
        }
        const long Modulus = (1L << 61) - 1;
        long hash = 0;
        foreach (char ch in text)
        {
            hash = (hash * 1000003 + ch) % Modulus;
        }
        long result = FitsSigned(hash);
        if (text.Length >= StringHashCacheThreshold)
        {
            // AddOrUpdate 处理并发下的重复插入；值相同，谁赢都无所谓
            StringHashes.AddOrUpdate(text, new StrongBox<long>(result));
        }
        return result;
    }

    private static long BytesHash(PyBytes bytes)
    {
        const long Modulus = (1L << 61) - 1;
        long hash = 0;
        foreach (byte b in bytes.Span)
        {
            hash = (hash * 1000003 + b) % Modulus;
        }
        return FitsSigned(hash);
    }

    // 两项探针与一般tuple共享同一乘加内核、调用顺序和收尾；不物化临时tuple。
    internal static long TwoStringTupleHash(string first, string second)
    {
        long hash = TupleHashStep(0x345678, first);
        return FitsSigned(TupleHashStep(hash, second));
    }

    private static long TupleHashStep(long hash, object? item) =>
        unchecked(hash * 1000003 ^ Of(item));

    private static long TupleHash(PyTuple tuple)
    {
        long hash = 0x345678;
        foreach (object? item in tuple.Items)
        {
            hash = TupleHashStep(hash, item);
        }
        return FitsSigned(hash);
    }

    private static long SetHash(PyFrozenSet set)
    {
        long hash = 0;
        foreach (object? item in set.Items)
        {
            hash = unchecked(hash ^ Of(item));
        }
        return FitsSigned(hash);
    }

    private static long BigIntegerHash(BigInteger value)
    {
        // Remainder 保被除数符号，负数不能补正模；全表示共享同一整数值 hash。
        return NormalizeHashSentinel((long)BigInteger.Remainder(value, IntegerHashModulus));
    }

    private static long DoubleHash(double value)
    {
        if (double.IsNaN(value))
        {
            return 0;
        }
        if (double.IsInfinity(value))
        {
            return value > 0 ? 314159 : -314159;
        }
        // 与整数值相等的浮点必须哈希到同一个值：hash(1.0) == hash(1)
        if (Math.Floor(value) == value)
        {
            // 上界用精确 2^63 且不包含它；double(long.MaxValue) 已舍入到 2^63。
            if (value >= long.MinValue && value < 9223372036854775808.0) return IntegerValueHash((long)value);
            // 超出 i64 的整数浮点仍须与同值 BigInteger 命中同一字典/集合键。
            return BigIntegerHash(new BigInteger(value));
        }
        // 有限非整数也按精确有理数hash，与Decimal相等时不能分裂字典键。
        return PyFiniteNumericHash.Float(value);
    }

    private static long FitsSigned(long value) => value;

    private static PyTypeError Unhashable(string typeName) =>
        new($"unhashable type: '{typeName}'");
}

/// <summary>
/// 字典 / 集合的键包装：把「Python 相等 + 哈希」映射成 CLR 的 <see cref="IEqualityComparer{T}"/>。
/// </summary>
public sealed partial class PyKeyComparer : IEqualityComparer<object>
{
    /// <summary>共享实例。</summary>
    public static readonly PyKeyComparer Instance = new();

    /// <summary>按 Python 规则比较相等（显式实现，避免与 <see cref="object.Equals(object)"/> 混淆）。</summary>
    /// <remarks>
    /// 比数值相等多一层身份快判，对应 CPython 字典查找里的 <c>ep-&gt;me_key == key</c> 指针比较：
    /// 同一个 nan 对象作为键时必须能查到自己。
    /// </remarks>
    /// <param name="x">左值。</param>
    /// <param name="y">右值。</param>
    bool IEqualityComparer<object>.Equals(object? x, object? y) =>
        ReferenceEquals(x, y) || PyHash.EqualCore(x, y, key: true);

    // 精确CLR键直接采用本域hash/eq，避免进入foreign事实识别分派；NativeAOT整体对照验证此快路。
    // tuple只承认证据明确的原生根布局，用户派生类型仍沿完整协议与foreign事实检查。
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.AggressiveInlining)]
    internal static bool IsNativeKey(object? key) =>
        key is long or string or int or bool or double or System.Numerics.BigInteger or PyNone
        || key?.GetType() == typeof(PyTuple);

    /// <summary>按 Python 规则计算哈希。</summary>
    /// <param name="obj">键。</param>
    public int GetHashCode(object obj)
    {
        long hash = PyHash.HashCore(obj, key: true);
        return unchecked((int)(hash ^ (hash >> 32)));
    }
}

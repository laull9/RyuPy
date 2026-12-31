using System;
using System.Collections.Generic;
using System.Numerics;

namespace RyuPy.Runtime;

/// <summary>
/// 内建函数的运行时分派（`len` / `sorted` / `min` / `isinstance` …）。
/// </summary>
/// <remarks>
/// 编译器把调用点统一改写成 <c>PyOps.CallBuiltin(name, args, kwNames, kwValues)</c>。
/// 这样做的理由：内建函数的行为由 Python 的对象协议决定，编译期只需知道名字；
/// 关键字参数的绑定/报错也在这里统一处理。
///
/// 每个内建函数都显式声明允许的关键字（见 <see cref="RejectUnknownKeywords"/>），
/// 未知关键字立即抛 `TypeError`，避免“多了个参数却被静默忽略”。
/// </remarks>
public static partial class PyOps
{
    private static object? BuiltinDispatch(
        string name,
        object?[] args,
        string[] kwNames,
        object?[] kwValues
    ) => name switch
    {
#if NATIVE_FROZEN_FORWARD
        "@frozen-forward-compile" when kwNames.Length == 0 => PyFrozenForward.Select(args),
        "@frozen-forward-exec" when kwNames.Length == 0 => PyFrozenForward.Publish(args),
        "@frozen-forward-update" when kwNames.Length == 0 => PyFrozenForward.Merge(args),
#endif
        "@exec-begin" or "@exec-copy" or "@exec-store" or "@exec-end"
            => PyStaticExec.Invoke(name, args),
        "exec" => throw new PyNotImplementedError("native exec requires a statically compiled call site"),
        "type" => PyTypeCall.Invoke(args, kwNames),
        "object" => PyBaseObject.Create(args, kwNames),
        "slice" => PySlice.Create(args, kwNames),
        "exit" or "quit" => CallValue(PySiteQuitters.Get(name), args, kwNames, kwValues),
        "len" => BuiltinLen(args, kwNames),
        "format" => PyBuiltinFormat.Invoke(args, kwNames),
        "pow" => PyPowerBuiltin.Invoke(args, kwNames, kwValues),
        "divmod" => PyDivmodBuiltin.Invoke(args, kwNames),
        "ord" => WithKeywords(name, args, kwNames, () => UnicodeOrd(Single(name, args))),
        "chr" => WithKeywords(name, args, kwNames, () => UnicodeChr(Single(name, args))),
        "oct" or "hex" => PyPrefixedIntegerBuiltin.Invoke(name, args, kwNames),
        "list" => BuiltinListOrTuple(args, kwNames, tuple: false),
        "tuple" => BuiltinListOrTuple(args, kwNames, tuple: true),
        "set" => BuiltinSequenceConstruct(args, kwNames, static items => new PySet(items)),
        "frozenset" => BuiltinSequenceConstruct(
            args,
            kwNames,
            static items => new PyFrozenSet(items)
        ),
        "dict" => BuiltinDictWithKeywords(args, kwNames, kwValues),
        "bytes" => args.Length == 0
            ? new PyBytes([])
            : new PyBytes(PyEncoding.ToBytes(args[0])),
        "bytearray" => args.Length == 0
            ? new PyByteArray([])
            : new PyByteArray(PyEncoding.ToBytes(args[0])),
        "sorted" => BuiltinSortedKw(args, kwNames, kwValues),
        "reversed" => BuiltinReversed(args, kwNames),
        "enumerate" => BuiltinEnumerate(args, kwNames, kwValues),
        "zip" => BuiltinZip(args, kwNames),
        "filter" => PyFilter.Create(args, kwNames, kwValues),
        "map" => PyMap.Create(args, kwNames, kwValues),
        "memoryview" => PyMemoryView.Create(args, kwNames, kwValues),
        "Ellipsis" => throw new PyTypeError("'ellipsis' object is not callable"),
        "NotImplemented" => throw new PyTypeError("'NotImplementedType' object is not callable"),
        "dir" => PyDir.Call(args, kwNames, kwValues),
        "sum" => BuiltinSum(args, kwNames, kwValues),
        "min" => BuiltinMinMax("min", args, kwNames, kwValues),
        "max" => BuiltinMinMax("max", args, kwNames, kwValues),
        "any" => BuiltinAnyAll("any", args, kwNames),
        "all" => BuiltinAnyAll("all", args, kwNames),
        "round" => BuiltinRound(args, kwNames),
        "range" => BuiltinRange(args, kwNames),
        "method" => PyExplicitMethod.Construct(args, kwNames),
        "hash" => WithKeywords(name, args, kwNames, () => (long)PyHash.Of(Single(name, args))),
        "repr" => WithKeywords(name, args, kwNames, () => PyRepr.ReprObject(Single(name, args))),
        "ascii" => PyStringTemplateConversions.BuiltinAscii(args, kwNames),
        "str" => PyStringConstructor.Invoke(args, kwNames, kwValues),
        "bool" => BuiltinBool(args, kwNames),
        "int" => PyIntConstructor.Invoke(args, kwNames, kwValues),
        "complex" => PyComplex.Construct(args, kwNames, kwValues),
        "float" => PyFloatConstructor.Invoke(args, kwNames, kwValues),
        "abs" => BuiltinAbs(args, kwNames),
        "iter" => BuiltinIter(args, kwNames),
        "next" => BuiltinNext(args, kwNames),
        "id" => WithKeywords(name, args, kwNames, () => Identity(Single(name, args))),
        "isinstance" => BuiltinIsInstance(args, kwNames),
        "issubclass" => BuiltinIsSubclass(args, kwNames),
        "property" => BuiltinProperty(args, kwNames),
        "staticmethod" => BuiltinDescriptorWrapper(args, kwNames, "staticmethod", static v => new PyStaticMethod(v)),
        "classmethod" => BuiltinDescriptorWrapper(args, kwNames, "classmethod", static v => new PyClassMethod(v)),
        "super" => PyLexicalSuper.LegacyConstruct(args, kwNames),
        "vars" => BuiltinVars(args, kwNames),
        "getattr" => BuiltinGetAttr(args, kwNames),
        "hasattr" => BuiltinHasAttr(args, kwNames),
        "setattr" => BuiltinSetAttr(args, kwNames),
        "delattr" => PyAttributeDeletion.Invoke(args, kwNames),
        "locals" => UnsupportedFunctionLocals(args, kwNames),
        "open" => PyIO.Open(args, kwNames, kwValues),
        "input" => BuiltinInput(args, kwNames),
        "print" => BuiltinPrint(args, kwNames, kwValues),
        "callable" => WithKeywords(
            name,
            args,
            kwNames,
            () => IsCallable(Single(name, args))
        ),
        _ => throw new PyNameError($"name '{name}' is not defined"),
    };

    // ───────────────────────── 关键字工具 ─────────────────────────

    private static void RejectUnknownKeywords(
        string name,
        string[] names,
        params string[] allowed
    )
    {
        foreach (string given in names)
        {
            if (Array.IndexOf(allowed, given) < 0)
            {
                throw new PyTypeError(
                    $"{name}() got an unexpected keyword argument '{given}'"
                );
            }
        }
    }

    private static object? KeywordValue(string[] names, object?[] values, string key)
    {
        int index = Array.IndexOf(names, key);
        return index >= 0 ? values[index] : null;
    }

    private static bool KeywordBool(string[] names, object?[] values, string key) =>
        KeywordValue(names, values, key) is { } value && Truthy(value);

    /// <summary>没有关键字时才允许调用的内建（保持错误消息一致）。</summary>
    private static object? WithKeywords(
        string name,
        object?[] args,
        string[] names,
        Func<object?> body
    )
    {
        if (names.Length > 0)
        {
            throw new PyTypeError(
                $"{name}() got an unexpected keyword argument '{names[0]}'"
            );
        }
        return body();
    }

    // ───────────────────────── 构造 ─────────────────────────

    private static object? BuiltinLen(object?[] args, string[] names)
    {
        // 实参已求值和展开；只准备本层绑定错误，不包住用户长度协议正文。
        if (names.Length != 0) throw LengthError(new PyTypeError("len() takes no keyword arguments"));
        if (args.Length != 1)
            throw LengthError(new PyTypeError($"len() takes exactly one argument ({args.Length} given)"));
        return Len(args[0]);
    }

    // CPython 的 list/tuple/sorted 先取一次迭代器，再向原源对象求长度提示。
    // 只复用普通用户对象的消费协议；不能把它下沉到 ToSequence（set、max 等没有该副作用）。
    private static bool NeedsSourceHint(object? source) =>
        source is PyInstanceIterator
        || source is PyInstance { ForeignInstance: null } instance && instance.GetType() == typeof(PyInstance);

    private static PyList MaterializeWithSourceHint(object source)
    {
        var result = new PyList();
        // 复用既有 iter / len / length_hint / next 的异常边界；合法提示仅预留至多 4096 槽。
        ExtendList(result, source);
        return result;
    }

    private static object BuiltinListOrTuple(object?[] args, string[] names, bool tuple)
    {
        string name = tuple ? "tuple" : "list";
        RejectUnknownKeywords(name, names);
        if (args.Length > 1)
            throw new PyTypeError($"{name} expected at most 1 argument, got {args.Length}");
        if (args.Length == 1 && NeedsSourceHint(args[0]))
        {
            PyList result = MaterializeWithSourceHint(args[0]!);
            return tuple ? new PyTuple([.. result.Items]) : result;
        }
        object?[] items = args.Length == 0 ? [] : ToSequence(args[0]);
        return tuple ? new PyTuple(items) : new PyList(items);
    }

    private static object BuiltinSequenceConstruct(
        object?[] args,
        string[] names,
        Func<object?[], object> construct
    )
    {
        RejectUnknownKeywords("sequence", names);
        object?[] items = args.Length == 0 ? [] : ToSequence(args[0]);
        return construct(items);
    }

    private static object BuiltinDictWithKeywords(
        object?[] args,
        string[] names,
        object?[] values
    )
    {
        var dict = new PyDict();
        CallDictUpdate(dict, args, names, values, construct: true);
        return dict;
    }

    // ───────────────────────── 迭代集合 ─────────────────────────

    private static object BuiltinSortedKw(
        object?[] args,
        string[] names,
        object?[] values
    )
    {
        RejectUnknownKeywords("sorted", names, "key", "reverse");
        object? source = Single("sorted", args);
        // 精确原生序列的旧快照已独立于源；让其唯一私有列表直接成为返回值。
        // 带长度提示、派生载体或其它协议仍保留原构造和末端复制（含容量收束）。
        PyList? result = source is PyList
            || (source is PyTuple && source.GetType() == typeof(PyTuple))
            || source is PyDictView { UseLayoutProtocol: false }
            ? new PyList(ToSequence(source))
            : null;
        var list = result?.Items ?? (NeedsSourceHint(source)
            ? MaterializeWithSourceHint(source!).Items
            : new List<object?>(ToSequence(source)));
        object? key = KeywordValue(names, values, "key");
        bool reverse = KeywordBool(names, values, "reverse");
        PySort.SortBy(
            list,
            reverse,
            key is null or PyNone
                ? null
                : item => CallValue(key, [item], [], [])
        );
        return result ?? new PyList(list);
    }

    private static object BuiltinReversed(object?[] args, string[] names)
    {
        RejectUnknownKeywords("reversed", names);
        object? value = Single("reversed", args);
        if (value is PyListInstance list) return PyListProtocols.Reversed(list);
        if (value is PyDictInstance dict) return PyDictSubclassDispatch.Reversed(dict) ?? PyNone.Instance;
        if (value is PyDictView { UseLayoutProtocol: true } view) return PyDictViewProtocols.Iter(view, reverse: true);
        // 普通实例也必须优先使用类型上的反向协议，不能先迭代物化（可能无限或有副作用）。
        if (value is PyInstance instance && instance.Class.TryLookup("__reversed__", out _, out object? raw))
        {
            if (raw is null or PyNone) throw new PyTypeError($"'{instance.Class.Name}' object is not reversible");
            if (PyObject.TryMethod(value, "__reversed__", [], out object? ordinary)) return ordinary ?? PyNone.Instance;
        }
        if (value is PyNativeObject && PyObject.TryMethod(value, "__reversed__", [], out object? reversed))
            return reversed ?? PyNone.Instance;
        if (value is PyList plainList) return PyListProtocols.Reversed(plainList);
        if (value is PyRange range) return new RangeReverseIterator(range);
        if (IsOrdinaryReverseSequence(value) && value is PyInstance sequence)
        {
            if (!sequence.Class.TryLookup("__getitem__", out _, out _))
                throw new PyTypeError($"'{sequence.Class.Name}' object is not reversible");
            return new SequenceReverseIterator(sequence, Len(sequence));
        }
        object?[] items = ToSequence(value);
        return new PyReversedIter(items);
    }

    // 只接纳已完成的普通词法类，包括全部祖先；原生、外部及特殊布局保留旧路径。
    internal static bool IsOrdinaryReverseSequence(object? value)
    {
        if (value is not PyInstance { ForeignInstance: null } instance || value.GetType() != typeof(PyInstance))
            return false;
        var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        for (PyClass? cls = instance.Class; cls is not null; cls = cls.BaseClass)
            if (!seen.Add(cls) || !cls.IsCompletedOrdinaryLexicalBase || cls.NativeDefinitionModule is not null
                || cls.Template is not null || cls.HasSlotLayout || cls.HasMultipleInheritance
                || cls.HasDictC3Layout || cls.IsLexicalFactoryFamily || cls.HasForeignHierarchy || cls.ForeignClass is not null)
                return false;
        return true;
    }

    private sealed class SequenceReverseIterator(PyInstance source, long length) : IPyIterator
    {
        private PyInstance? _source = source;
        private long _index = length - 1;
        private object? _current;

        public bool MoveNext()
        {
            if (_source is not { } seq || _index < 0)
            {
                End();
                return false;
            }
            try
            {
                object? result = GetItem(seq, _index);
                // 回调可以重入本游标，因此扣减实际共享下标，而不是调用前的快照。
                if (_source is not null) _index--;
                _current = result;
                return true;
            }
            catch (PyIndexError) { End(); return false; }
            catch (PyStopIteration) { End(); return false; }
            catch { End(); throw; }
        }

        private void End()
        {
            _source = null;
            _index = -1;
            _current = null;
        }

        public object? Current() => _current;
    }

    // range 的端点均为 long，但跨度、步长绝对值与元素计数可能不可表示为 long。
    // 仅保存剩余计数和下一个真实元素；不构造可能溢出的反向 range 或调用 Length。
    private sealed class RangeReverseIterator : IPyIterator
    {
        private readonly long _step;
        private ulong _remaining;
        private long _next;
        private long _current;

        internal RangeReverseIterator(PyRange range)
        {
            _step = range.Step;
            if (range.IsEmpty) return;
            Int128 step = _step;
            Int128 span = step > 0 ? (Int128)range.Stop - range.Start : (Int128)range.Start - range.Stop;
            Int128 stride = step > 0 ? step : -step;
            Int128 count = 1 + (span - 1) / stride;
            _remaining = checked((ulong)count);
            _next = checked((long)((Int128)range.Start + (count - 1) * step));
        }

        public bool MoveNext()
        {
            if (_remaining == 0) return false;
            _current = _next;
            _remaining--;
            // 不计算不存在的下一项，特别是 long.MinValue 步长及跨零端点。
            if (_remaining != 0) _next = checked((long)((Int128)_current - _step));
            return true;
        }

        public object Current() => _current;
    }

    private static object BuiltinEnumerate(
        object?[] args,
        string[] names,
        object?[] values
    )
    {
        RejectUnknownKeywords("enumerate", names, "start");
        if (args.Length < 1)
        {
            throw new PyTypeError("enumerate expected at least 1 argument, got 0");
        }
        if (args.Length > 2)
        {
            throw new PyTypeError($"enumerate expected at most 2 arguments, got {args.Length}");
        }
        // `start` 既可以按位置也可以按关键字传
        object? raw = args.Length > 1 ? args[1] : KeywordValue(names, values, "start");
        if (raw is BigInteger big && (big < long.MinValue || big > long.MaxValue))
            return new PyEnumerateIter(PyIter.Create(args[0]), big);
        long start = raw is null ? 0 : ToIndex(raw, "start");
        return new PyEnumerateIter(PyIter.Create(args[0]), start);
    }

    private static object BuiltinZip(object?[] args, string[] names)
    {
        RejectUnknownKeywords("zip", names);
        var inputs = new List<IPyIterator>(args.Length);
        foreach (object? arg in args)
        {
            inputs.Add(PyIter.Create(arg));
        }
        return new PyZipIter(inputs);
    }

    private static object BuiltinSum(object?[] args, string[] names, object?[] values) =>
        BuiltinSumFast(args, names, values);

    private static object? BuiltinMinMax(
        string name,
        object?[] args,
        string[] names,
        object?[] values
    )
    {
        RejectUnknownKeywords(name, names, "key", "default");
        object? key = KeywordValue(names, values, "key");
        bool hasDefault = Array.IndexOf(names, "default") >= 0;
        object? fallback = KeywordValue(names, values, "default");
        if (args.Length > 1 && hasDefault)
        {
            throw new PyTypeError($"Cannot specify a default for {name}() with multiple positional arguments");
        }

        // 仅已知原生实物游标按元素消费；其他来源和多参数保留原有路径。
        if (args.Length == 1)
        {
            // 直接list仍在首次key前完整物化旧背板，保留原有对象身份与布局。
            List<object?>? liveItems = args[0] is PyList list ? list.Items : null;
            IPyIterator? cursor = args[0] switch
            {
                PyRange range => new PyRangeIter(range),
                PyRangeIter rangeCursor => rangeCursor,
                PyIter plainCursor when plainCursor.IsPlainMinMaxCursor => plainCursor,
                _ => null,
            };
            if (liveItems is not null || cursor is not null)
            {
                return BuiltinMinMaxLive(name, key, hasDefault, fallback, liveItems, cursor);
            }
        }

        List<object?> items;
        if (args.Length == 1)
        {
            items = [.. ToSequence(args[0])];
        }
        else if (args.Length >= 2)
        {
            items = [.. args];
        }
        else
        {
            throw new PyTypeError($"{name} expected at least 1 argument, got 0");
        }
        if (items.Count == 0)
        {
            if (hasDefault)
            {
                return fallback;
            }
            throw new PyValueError($"{name}() arg is an empty sequence");
        }

        Func<object?, object?> keyOf = key is null or PyNone
            ? static item => item
            : item => CallValue(key, [item], [], []);

        object? best = items[0];
        object? bestKey = keyOf(best) ?? PyNone.Instance;
        bool wantLarger = name == "max";
        for (int i = 1; i < items.Count; i++)
        {
            object? candidateKey = keyOf(items[i]) ?? PyNone.Instance;
            bool better = wantLarger
                ? Compare(Lt, bestKey ?? PyNone.Instance, candidateKey ?? PyNone.Instance)
                : Compare(Lt, candidateKey ?? PyNone.Instance, bestKey ?? PyNone.Instance);
            if (better)
            {
                best = items[i];
                bestKey = candidateKey;
            }
        }
        return best;
    }

    private static object? BuiltinMinMaxLive(
        string name,
        object? key,
        bool hasDefault,
        object? fallback,
        List<object?>? liveItems,
        IPyIterator? cursor
    )
    {
        int index = 0;
        if (!TryNextMinMax(liveItems, cursor, ref index, out object? best))
        {
            if (hasDefault) return fallback;
            throw new PyValueError($"{name}() arg is an empty sequence");
        }

        bool useKey = key is not (null or PyNone);
        object? bestKey = (useKey ? CallValue(key, [best], [], []) : best) ?? PyNone.Instance;
        bool wantLarger = name == "max";
        while (TryNextMinMax(liveItems, cursor, ref index, out object? candidate))
        {
            object? candidateKey = (useKey ? CallValue(key, [candidate], [], []) : candidate) ?? PyNone.Instance;
            // 不在本次改变原有比较方向或空值规整；仅改变消费时点。
            bool better = wantLarger
                ? Compare(Lt, bestKey ?? PyNone.Instance, candidateKey ?? PyNone.Instance)
                : Compare(Lt, candidateKey ?? PyNone.Instance, bestKey ?? PyNone.Instance);
            if (better)
            {
                best = candidate;
                bestKey = candidateKey;
            }
        }
        return best;
    }

    private static bool TryNextMinMax(
        List<object?>? liveItems,
        IPyIterator? cursor,
        ref int index,
        out object? item
    )
    {
        if (liveItems is not null)
        {
            // list游标按实时下标推进；回调增删或替换元素可见。
            if (index < liveItems.Count)
            {
                item = liveItems[index++];
                return true;
            }
        }
        else if (cursor!.MoveNext())
        {
            item = cursor.Current();
            return true;
        }
        item = null;
        return false;
    }

    private static object BuiltinAnyAll(string name, object?[] args, string[] names)
    {
        RejectUnknownKeywords(name, names);
        bool wantAny = name == "any";
        // all/any 与 for 一样逐项消费。不提前耗尽、关闭借来的迭代器，也不读取长度提示。
        // 真值判断必须发生在下一次 MoveNext 之前，用户异常和容器改动均可见。
        object? source = Single(name, args);
        var iterator = PyIter.Create(source is object?[] buffer ? new PyTuple(buffer) : source);
        while (iterator.MoveNext())
        {
            if (Truthy(iterator.Current()) == wantAny) return wantAny;
        }
        return !wantAny;
    }

    private static object? BuiltinRound(object?[] args, string[] names)
    {
        RejectUnknownKeywords("round", names);
        if (args.Length < 1 || args.Length > 2)
        {
            throw new PyTypeError($"round expected 1 or 2 arguments, got {args.Length}");
        }
        if (PyPrimitiveRound.TryInvoke(args[0], args.Length == 2 ? args[1] : null, out object? exact))
            return exact!;
        if (args[0] is long or int or BigInteger)
        {
            BigInteger integer = PyInt.ToBigInteger(args[0]!);
            if (args.Length == 2)
            {
                long digits = ToIndex(args[1]!, "ndigits");
                return digits >= 0
                    ? PyInt.Normalize(integer)
                    : PyInt.Normalize(RoundBigInteger(integer, (int)-digits));
            }
            return PyInt.Normalize(integer);
        }
        double value = ToDouble(args[0]!);
        if (double.IsNaN(value) || double.IsInfinity(value))
        {
            if (args.Length == 2)
            {
                return value;
            }
            throw new PyValueError(
                double.IsNaN(value)
                    ? "cannot convert float NaN to integer"
                    : "cannot convert float infinity to integer"
            );
        }
        if (args.Length == 2)
        {
            long digits = ToIndex(args[1]!, "ndigits");
            if (digits < 0)
            {
                // 负 ndigits：按 10^(-digits) 取整（`round(123.456, -1) == 120.0`）
                double unit = Math.Pow(10, -digits);
                return Math.Round(value / unit, MidpointRounding.ToEven) * unit;
            }
            // 直接缩放成 double 会在 2.675 这类“二进制略小于中点”的值上
            // 恰好落回 267.5，从而多进一位（CPython 得 2.67）。这里按 double 的
            // 精确二进制分解做十进制舍入，结果与 CPython 的 round 一致。
            if (digits > 15)
            {
                return value;
            }
            return RoundDoubleExact(value, (int)digits);
        }
        return (long)Math.Round(value, MidpointRounding.ToEven);
    }

    /// <summary>
    /// 按 double 的精确二进制值做十进制四舍五入（银行家舍入）。
    /// </summary>
    /// <remarks>
    /// double 可以表示为 <c>m * 2^e</c>：拆出尾数与指数后乘以 <c>5^d</c> 并调整
    /// 二进制指数，就得到精确的 <c>value * 10^d</c>，再对 2 的幂做「取半、向偶数」。
    /// 这样 <c>round(2.675, 2)</c> 会得到 2.67（真实二进制值小于中点），与 CPython 一致。
    /// </remarks>
    private static double RoundDoubleExact(double value, int digits)
    {
        bool negative = value < 0;
        long bits = BitConverter.DoubleToInt64Bits(Math.Abs(value));
        int biasedExponent = (int)((bits >> 52) & 0x7FF);
        long mantissa = bits & 0xF_FFFF_FFFF_FFFF;
        int exponent;
        if (biasedExponent == 0)
        {
            exponent = 1 - 1023 - 52;
        }
        else
        {
            mantissa |= 1L << 52;
            exponent = biasedExponent - 1023 - 52;
        }

        BigInteger scaled = new BigInteger(mantissa) * BigInteger.Pow(5, digits);
        int shift = exponent + digits;
        BigInteger rounded;
        if (shift >= 0)
        {
            rounded = scaled << shift;
        }
        else
        {
            int k = -shift;
            BigInteger quotient = BigInteger.DivRem(
                scaled,
                BigInteger.One << k,
                out BigInteger remainder
            );
            BigInteger half = BigInteger.One << (k - 1);
            if (remainder > half || (remainder == half && !quotient.IsEven))
            {
                quotient += 1;
            }
            rounded = quotient;
        }
        if (negative)
        {
            rounded = -rounded;
        }
        return (double)rounded / Math.Pow(10, digits);
    }

    private static BigInteger RoundBigInteger(BigInteger value, int digits)
    {
        BigInteger scale = BigInteger.Pow(10, digits);
        BigInteger quotient = BigInteger.DivRem(value, scale, out BigInteger remainder);
        BigInteger twice = BigInteger.Abs(remainder) * 2;
        if (twice > scale || (twice == scale && !quotient.IsEven))
        {
            quotient += value.Sign >= 0 ? 1 : -1;
        }
        return quotient * scale;
    }

    private static object BuiltinRange(object?[] args, string[] names)
    {
        RejectUnknownKeywords("range", names);
        return args.Length switch
        {
            1 => new PyRange(0, ToIndex(args[0]!, "range"), 1),
            2 => new PyRange(ToIndex(args[0]!, "range"), ToIndex(args[1]!, "range"), 1),
            3 => new PyRange(
                ToIndex(args[0]!, "range"),
                ToIndex(args[1]!, "range"),
                ToIndex(args[2]!, "range")
            ),
            _ => throw new PyTypeError($"range expected 1 to 3 arguments, got {args.Length}"),
        };
    }

    private static object? BuiltinNext(object?[] args, string[] names)
    {
        RejectUnknownKeywords("next", names);
        if (args.Length is < 1 or > 2)
        {
            throw new PyTypeError($"next expected 1 or 2 arguments, got {args.Length}");
        }
#if NATIVE_ASYNC_GENERATORS
        if (args[0] is PyAsyncGenerator.Operation operation)
            return operation.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
#endif
        if (args[0] is PyCoroutineIterator coroutine)
            return coroutine.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyGenerator generator)
            return generator.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyFilter filter)
            return filter.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PySliceIterator slice)
            return slice.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyEnumerateIter enumerate)
            return enumerate.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyZipIter zip)
            return zip.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyCallableIterator callable)
            return callable.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyMap map)
            return map.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyStarMap starMap)
            return starMap.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyInstance instance)
        {
            try
            {
                if (PyIteratorNext.TryCall(instance, out object? next))
                {
                    return next;
                }
            }
            catch (PyStopIteration)
            {
                if (args.Length == 2)
                {
                    return args[1];
                }
                throw;
            }
            if (args.Length == 2)
            {
                return args[1];
            }
            throw new PyTypeError(
                $"'{instance.Class.Name}' object is not an iterator"
            );
        }
        IPyIterator iterator = args[0] is IPyIterator it
            ? it
            : throw new PyTypeError(
                $"'{PyRepr.TypeName(args[0])}' object is not an iterator"
            );
        if (iterator.MoveNext())
        {
            return iterator.Current();
        }
        if (args.Length == 2)
        {
            return args[1];
        }
        throw new PyStopIteration(null);
    }

    // ───────────────────────── 对象内建 ─────────────────────────

    /// <summary>
    /// `id(x)`：稳定标识。对象身份由运行时的引用决定；装箱数值每次调用可能不同，
    /// 与 CPython 的地址语义存在已登记偏差（compatibility.md D002）。
    /// </summary>
    private static long Identity(object? value) =>
        value is null ? 0 : System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(value);

    private static object BuiltinIsInstance(object?[] args, string[] names)
    {
        RejectUnknownKeywords("isinstance", names);
        if (args.Length != 2)
        {
            throw new PyTypeError($"isinstance expected 2 arguments, got {args.Length}");
        }
        return MatchesType(args[0], args[1]);
    }

}

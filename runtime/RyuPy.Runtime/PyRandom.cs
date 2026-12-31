using System;
using System.Collections.Generic;
using System.Numerics;
using System.Security.Cryptography;
using System.Text;

namespace RyuPy.Runtime;

/// <summary>random原生模块：模块方法绑定同一默认实例，显式Random实例各有独立MT状态。</summary>
public static class PyRandomModule
{
    private static readonly Lazy<Dictionary<string, object?>> Attributes = new(Build);
    /// <summary>返回稳定模块导出；不使用System.Random冒充CPython随机序列。</summary>
    public static Dictionary<string, object?> CreateAttributes() => Attributes.Value;
    private static Dictionary<string, object?> Build()
    {
        var defaults = new PyRandom(PyNone.Instance);
        var factory = PyNativeFunctions.Create("Random", ["x"], [PyNone.Instance], 0, a => new PyRandom(a[0]));
        var result = new Dictionary<string, object?>(StringComparer.Ordinal)
        {
            ["Random"] = new PyNativeType("Random", "random", (args, names, values) =>
                PyOps.CallValue(factory, args, names, values), value => value is PyRandom),
        };
        foreach (string name in new[] { "seed", "random", "getrandbits", "randrange", "randint", "choice", "shuffle", "sample", "choices",
            "getstate", "setstate", "gauss" }) result[name] = defaults.GetAttr(name);
        return result;
    }
}

/// <summary>受限Random实例；精确复现固定CPython的取字顺序、拒绝采样与53位浮点转换。</summary>
public sealed class PyRandom : PyNativeObject
{
    private readonly PyRandomState _state = new();
    internal PyRandom(object? seed) => Seed(seed, 2L);
    /// <inheritdoc />
    public override string TypeName => "Random";
    /// <inheritdoc />
    public override object? GetAttr(string name) => name switch
    {
        "seed" => PyNativeFunctions.Create(name, ["a", "version"], [PyNone.Instance, 2L], 0,
            a => { Seed(a[0], a[1]); return null; }),
        "random" => PyNativeFunctions.Create(name, [], [], 0, _ => _state.Random()),
        "getrandbits" => PyNativeFunctions.Create(name, ["k"], [null], 1,
            a => Integer(_state.Bits(BitCount(a[0]))), ["posonly"]),
        "randrange" => PyNativeFunctions.Create(name, ["start", "stop", "step"], [null, PyNone.Instance, 1L], 1,
            a => Integer(Range(a[0], a[1], a[2]))),
        "randint" => PyNativeFunctions.Create(name, ["a", "b"], [null, null], 2,
            a => Integer(Range(a[0], PyOps.Binary(PyOps.Add, a[1]!, 1L), 1L))),
        "choice" => PyNativeFunctions.Create(name, ["seq"], [null], 1, a => Choice(a[0])),
        "shuffle" => PyNativeFunctions.Create(name, ["x"], [null], 1, a => { Shuffle(a[0]); return null; }),
        "sample" => PyNativeFunctions.Create(name, ["population", "k", "counts"], [null, null, PyNone.Instance], 2,
            a => Sample(a[0], a[1], a[2]), ["pos", "pos", "kwonly"]),
        "choices" => PyNativeFunctions.Create(name, ["population", "weights", "cum_weights", "k"], [null, PyNone.Instance, PyNone.Instance, 1L], 1,
            a => Choices(a[0], a[1], a[2], a[3]), ["pos", "pos", "kwonly", "kwonly"]),
        "getstate" or "setstate" or "gauss" => Unsupported(name),
        _ => throw Missing(name),
    };

    private static PyFunction Unsupported(string name) => new(name, PySignature.Create(name, [], [], []),
        (_, _, _, _) => throw new PyNotImplementedError("random." + name + " is not supported"), [], false);

    private void Seed(object? seed, object? version)
    {
        // 仅接受实际内置标量，不让未支持的version对象触发用户相等协议。
        bool versionTwo = version switch
        {
            long value => value == 2,
            int value => value == 2,
            BigInteger value => value == 2,
            double value => value == 2,
            float value => value == 2,
            _ => false,
        };
        if (!versionTwo) throw new PyNotImplementedError("random seed supports only scalar version 2");
        if (seed is null or PyNone)
        {
            // 未给种子使用操作系统熵；MT输出仍不是密码学随机数。
            byte[] entropy = RandomNumberGenerator.GetBytes(624 * 4);
            var words = new uint[624];
            for (int index = 0; index < words.Length; index++)
                words[index] = System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(entropy.AsSpan(index * 4, 4));
            _state.SeedWords(words);
            return;
        }
        if (PyInt.IsInt(seed)) { _state.Seed(PyInt.ToBigInteger(seed!)); return; }
        byte[] bytes;
        switch (seed)
        {
            case string text:
                try { bytes = new UTF8Encoding(false, true).GetBytes(text); }
                catch (EncoderFallbackException) { throw new PyUnicodeEncodeError("surrogates not allowed in random string seed"); }
                break;
            case PyBytes immutable: bytes = immutable.Bytes; break;
            case PyByteArray mutable: bytes = mutable.Bytes.ToArray(); break;
            case double or float: throw new PyNotImplementedError("random float seeds are not supported");
            default: throw new PyTypeError("The only supported seed types are: None, int, float, str, bytes, and bytearray.");
        }
        // version=2把原字节接SHA-512摘要，再作为大端非负整数使用全部位。
        byte[] digest = SHA512.HashData(bytes);
        var expanded = new byte[bytes.Length + digest.Length];
        bytes.CopyTo(expanded, 0);
        digest.CopyTo(expanded, bytes.Length);
        _state.Seed(new BigInteger(expanded, isUnsigned: true, isBigEndian: true));
    }

    private static object Integer(BigInteger value)
    {
        if (value >= long.MinValue && value <= long.MaxValue) return PyInt.Box((long)value);
        return value;
    }

    private static BigInteger Index(object? value)
    {
        if (PyInt.IsInt(value)) return PyInt.ToBigInteger(value!);
        object? original = value;
        if (!PyObject.TryMethod(value, "__index__", [], out value))
            throw new PyTypeError($"'{PyRepr.TypeName(original)}' object cannot be interpreted as an integer");
        if (!PyInt.IsInt(value)) throw new PyTypeError("__index__ returned non-int");
        return PyInt.ToBigInteger(value!);
    }

    private static int BitCount(object? value)
    {
        BigInteger count = Index(value);
        if (count.Sign < 0) throw new PyValueError("number of bits must be non-negative");
        // 复用运行时大整数资源上限，不把超大请求转换为CLR数组溢出或内存崩溃。
        if (count > PyInt.MaxBitShift) throw new PyNotImplementedError("random bit count exceeds the runtime resource limit");
        return (int)count;
    }

    private BigInteger Below(BigInteger limit)
    {
        if (limit.Sign <= 0) throw new PyValueError("empty range for randrange()");
        long bits = limit.GetBitLength();
        if (bits > PyInt.MaxBitShift) throw new PyNotImplementedError("random range exceeds the runtime resource limit");
        // 必须是limit.bit_length()而非(limit-1).bit_length()；2的幂也保留拒绝采样的消费顺序。
        BigInteger candidate;
        do { candidate = _state.Bits((int)bits); } while (candidate >= limit);
        return candidate;
    }

    private BigInteger Range(object? start, object? stop, object? step)
    {
        BigInteger first = Index(start);
        if (stop is null or PyNone)
        {
            if (step is not long unit || unit != 1) throw new PyTypeError("Missing a non-None stop argument");
            return Below(first);
        }
        BigInteger end = Index(stop);
        BigInteger stride = Index(step);
        BigInteger width = end - first;
        if (stride.IsZero) throw new PyValueError("zero step for randrange()");
        if (stride == 1)
        {
            if (width.Sign <= 0) throw new PyValueError($"empty range in randrange({first}, {end})");
            return first + Below(width);
        }
        if (stride.Sign > 0 && width.Sign <= 0 || stride.Sign < 0 && width.Sign >= 0)
            throw new PyValueError("empty range for randrange()");
        BigInteger count = (BigInteger.Abs(width) - 1) / BigInteger.Abs(stride) + 1;
        return first + stride * Below(count);
    }

    private static long Length(object? sequence)
    {
        long count;
        if (PyObject.TryMethod(sequence, "__len__", [], out object? result))
        {
            BigInteger integer = Index(result);
            if (integer > long.MaxValue) throw new PyOverflowError("cannot fit int into an index-sized integer");
            if (integer.Sign < 0) throw new PyValueError("__len__() should return >= 0");
            count = (long)integer;
        }
        else count = PyOps.Len(sequence);
        if (count < 0) throw new PyValueError("__len__() should return >= 0");
        return count;
    }

    private object? Choice(object? sequence)
    {
        if (Length(sequence) == 0) throw new PyIndexError("Cannot choose from an empty sequence");
        // 两次len保持Python实现的可观察自定义序列协议，不先物化成list。
        return PyOps.GetItem(sequence, Integer(Below(Length(sequence))));
    }

    private void Shuffle(object? sequence)
    {
        for (long index = Length(sequence) - 1; index > 0; index--)
        {
            object selected = Integer(Below(index + 1));
            object? left = PyOps.GetItem(sequence, selected);
            object? right = PyOps.GetItem(sequence, index);
            PyOps.SetItem(sequence, index, left);
            PyOps.SetItem(sequence, selected, right);
        }
    }

    // 仅精确原生序列；不扩大 Sequence、派生载体或用户回调权限。
    private static long SampleLength(object? source) => source switch
    {
        PyList list => list.Count,
        PyTuple tuple when tuple.GetType() == typeof(PyTuple) => tuple.Length,
        PyRange range => range.Length,
        _ => throw new PyNotImplementedError("random.sample only supports ordinary list, tuple and range"),
    };

    private static object? SampleItem(object? source, long index) => source switch
    {
        PyList list => list.GetItem(index),
        PyTuple tuple when tuple.GetType() == typeof(PyTuple) => tuple.Items[(int)index],
        PyRange range => Integer((BigInteger)range.Start + (BigInteger)range.Step * index),
        _ => throw new PyNotImplementedError("random.sample only supports ordinary list, tuple and range"),
    };

    private static int SampleCount(object? k, long n)
    {
        if (PyInt.IsInt(k))
        {
            BigInteger count = PyInt.ToBigInteger(k!);
            if (count.Sign < 0 || count > n)
                throw new PyValueError("Sample larger than population or is negative");
            if (count > Array.MaxLength)
                throw new PyNotImplementedError("random.sample result exceeds the runtime resource limit");
            return (int)count;
        }
        if (k is double number)
        {
            if (!double.IsFinite(number) || number < 0 ||
                new BigInteger(number) > n || (new BigInteger(number) == n && number != Math.Truncate(number)))
                throw new PyValueError("Sample larger than population or is negative");
            throw new PyTypeError("can't multiply sequence by non-int of type 'float'");
        }
        if (k is string) throw new PyTypeError("'<=' not supported between instances of 'int' and 'str'");
        throw new PyNotImplementedError("random.sample only supports ordinary numeric k");
    }

    // 池与已选下标策略使用相同拒绝采样顺序；稀疏分支不枚举整个range。
    private long[] SampleIndices(long n, int k)
    {
        long setsize = 21;
        if (k > 5)
        {
            long power = 1, target = 3L * k;
            while (power < target) power *= 4;
            setsize += power;
        }
        var result = new long[k];
        if (n <= setsize)
        {
            if (n > Array.MaxLength)
                throw new PyNotImplementedError("random.sample pool exceeds the runtime resource limit");
            var pool = new long[(int)n];
            for (int i = 0; i < pool.Length; i++) pool[i] = i;
            for (int i = 0; i < k; i++)
            {
                int j = (int)Below(n - i);
                result[i] = pool[j];
                pool[j] = pool[(int)n - i - 1];
            }
        }
        else
        {
            var selected = new HashSet<long>();
            for (int i = 0; i < k; i++)
            {
                long j;
                do { j = (long)Below(n); } while (!selected.Add(j));
                result[i] = j;
            }
        }
        return result;
    }

    private PyList Sample(object? population, object? k, object? counts)
    {
        long n = SampleLength(population);
        BigInteger[]? cumulative = null;
        long total = n;
        if (counts is not (null or PyNone))
        {
            long countLength = SampleLength(counts);
            if (countLength != n)
                throw new PyValueError("The number of counts does not match the population");
            if (countLength > Array.MaxLength)
                throw new PyNotImplementedError("random.sample counts exceed the runtime resource limit");
            cumulative = new BigInteger[(int)countLength];
            BigInteger sum = BigInteger.Zero;
            bool negative = false, nonInteger = false;
            for (int i = 0; i < cumulative.Length; i++)
            {
                object? value = SampleItem(counts, i);
                if (value is double) { nonInteger = true; continue; }
                if (!PyInt.IsInt(value))
                    throw new PyNotImplementedError("random.sample only supports ordinary integer counts");
                BigInteger count = PyInt.ToBigInteger(value!);
                negative |= count.Sign < 0;
                sum += count;
                cumulative[i] = sum;
            }
            if (nonInteger) throw new PyTypeError("Counts must be integers");
            if (sum.Sign < 0) throw new PyValueError("Counts must be non-negative");
            if (negative)
                throw new PyNotImplementedError("random.sample negative individual counts are not supported");
            if (sum > long.MaxValue)
                throw new PyOverflowError("Python int too large to convert to C ssize_t");
            total = (long)sum;
        }

        int size = SampleCount(k, total);
        long[] chosen = SampleIndices(total, size);
        var items = new object?[size];
        for (int i = 0; i < chosen.Length; i++)
        {
            long index = chosen[i];
            if (cumulative is not null)
            {
                // bisect_right on cumulative counts, excluding the final total.
                int lo = 0, hi = cumulative.Length - 1;
                while (lo < hi)
                {
                    int mid = lo + (hi - lo) / 2;
                    if (index < cumulative[mid]) hi = mid;
                    else lo = mid + 1;
                }
                index = lo;
            }
            items[i] = SampleItem(population, index);
        }
        return new PyList(items);
    }

    private static long ChoicesLength(object? sequence)
    {
        if (sequence is PyList or PyRange || sequence is PyTuple tuple && tuple.GetType() == typeof(PyTuple))
            return SampleLength(sequence);
        throw new PyNotImplementedError("random.choices only supports ordinary list, tuple and range");
    }

    private static PyIndexError ChoicesIndexError(object? sequence) => sequence switch
    {
        PyTuple => new PyIndexError("tuple index out of range"),
        PyRange => new PyIndexError("range object index out of range"),
        _ => new PyIndexError("list index out of range"),
    };

    private static int ChoicesCount(object? k)
    {
        if (PyInt.IsInt(k))
        {
            BigInteger count = PyInt.ToBigInteger(k!);
            if (count < long.MinValue || count > long.MaxValue)
                throw new PyOverflowError("Python int too large to convert to C ssize_t");
            if (count.Sign <= 0) return 0;
            if (count > Array.MaxLength)
                throw new PyNotImplementedError("random.choices result exceeds the runtime resource limit");
            return (int)count;
        }
        if (k is double or string)
            throw new PyTypeError($"'{PyRepr.TypeName(k)}' object cannot be interpreted as an integer");
        throw new PyNotImplementedError("random.choices only supports ordinary integer k");
    }

    private PyList Choices(object? population, object? weights, object? cumulativeWeights, object? k)
    {
        long n = ChoicesLength(population);
        bool relative = weights is not (null or PyNone);
        bool cumulative = cumulativeWeights is not (null or PyNone);
        if (relative && cumulative)
            throw new PyTypeError("Cannot specify both weights and cumulative weights");
        if (!relative && !cumulative)
        {
            double size = PyDivmodBuiltin.AsFloat((BigInteger)n);
            int count = ChoicesCount(k);
            var result = new object?[count];
            for (int i = 0; i < count; i++)
            {
                // CPython even draws once before discovering an empty population.
                BigInteger index = new(Math.Floor(_state.Random() * size));
                if (index < 0 || index >= n) throw ChoicesIndexError(population);
                result[i] = SampleItem(population, (long)index);
            }
            return new PyList(result);
        }

        if (relative && PyInt.IsInt(weights))
            throw new PyTypeError($"The number of choices must be a keyword argument: k={PyRepr.Repr(weights)}");
        object? source = relative ? weights : cumulativeWeights;
        long length = ChoicesLength(source);
        if (length != n) throw new PyValueError("The number of weights does not match the population");
        if (length == 0) throw ChoicesIndexError(relative ? null : source);
        if (length > Array.MaxLength)
            throw new PyNotImplementedError("random.choices weights exceed the runtime resource limit");

        BigInteger[]? integers = null;
        double[]? floating = null;
        bool unsupportedOrder = false;
        object? first = SampleItem(source, 0);
        double total;
        if (PyInt.IsInt(first))
        {
            integers = new BigInteger[(int)length];
            BigInteger previous = BigInteger.Zero;
            for (int i = 0; i < integers.Length; i++)
            {
                object? item = SampleItem(source, i);
                if (!PyInt.IsInt(item))
                    throw new PyNotImplementedError("random.choices mixed weights are not supported");
                BigInteger value = PyInt.ToBigInteger(item!);
                BigInteger next = relative ? previous + value : value;
                unsupportedOrder |= next < previous;
                integers[i] = next;
                previous = next;
            }
            total = PyDivmodBuiltin.AsFloat(previous);
        }
        else if (first is double)
        {
            floating = new double[(int)length];
            double previous = 0.0;
            for (int i = 0; i < floating.Length; i++)
            {
                if (SampleItem(source, i) is not double value)
                    throw new PyNotImplementedError("random.choices mixed weights are not supported");
                double next = relative && i != 0 ? previous + value : value;
                unsupportedOrder |= (relative && value < 0.0) || next < previous || !double.IsFinite(next);
                floating[i] = next;
                previous = next;
            }
            total = previous + 0.0;
        }
        else throw new PyNotImplementedError("random.choices only supports ordinary integer or float weights");

        if (total <= 0.0) throw new PyValueError("Total of weights must be greater than zero");
        if (!double.IsFinite(total)) throw new PyValueError("Total of weights must be finite");
        if (unsupportedOrder)
            throw new PyNotImplementedError("random.choices negative or non-monotonic weights are not supported");

        int resultCount = ChoicesCount(k);
        var items = new object?[resultCount];
        for (int i = 0; i < resultCount; i++)
        {
            double threshold = _state.Random() * total;
            // CPython bisect_right(..., hi=n-1); never round an integer threshold to double.
            int lo = 0, hi = (int)length - 1;
            while (lo < hi)
            {
                int mid = lo + (hi - lo) / 2;
                bool before = integers is not null
                    ? PyInt.CompareWithDouble(integers[mid], threshold) is > 0
                    : threshold < floating![mid];
                if (before) hi = mid;
                else lo = mid + 1;
            }
            items[i] = SampleItem(population, lo);
        }
        return new PyList(items);
    }
}

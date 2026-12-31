using System;
using System.Collections.Generic;
using System.Numerics;

namespace RyuPy.Runtime;

/// <summary>
/// Python <c>range</c> 对象：惰性、可重复迭代。
/// </summary>
/// <remarks>
/// 普通数值函数的 <c>for i in range(...)</c> 使用计数循环；通用伴生体复用本对象迭代。
/// 本类也服务 `range(...)` 作为**值**出现的场合（`list(range(5))`、传给函数、`reversed` 等）。
/// </remarks>
public sealed class PyRange
{
    /// <summary>起点（包含）。</summary>
    public long Start { get; }
    /// <summary>终点（不包含）。</summary>
    public long Stop { get; }
    /// <summary>步长，不能为 0。</summary>
    public long Step { get; }

    /// <summary>构造 range；步长为 0 抛 <c>ValueError</c>。</summary>
    public PyRange(long start, long stop, long step)
    {
        if (step == 0)
        {
            throw new PyValueError("range() arg 3 must not be zero");
        }
        Start = start;
        Stop = stop;
        Step = step;
    }

    // 真值和迭代无需把长度缩小到 Py_ssize_t。
    internal bool IsEmpty => Step > 0 ? Start >= Stop : Start <= Stop;

    /// <summary>元素个数；超出有符号 64 位时与 CPython 的 len 一样抛出 OverflowError。</summary>
    public long Length
    {
        get
        {
            if (IsEmpty) return 0;
            // 非空时数学跨度在 [1, 2^64 - 1]；无符号差可精确表示跨零跨度和最小负步长的绝对值。
            ulong span = unchecked((ulong)(Step > 0 ? Stop - Start : Start - Stop));
            ulong stride = unchecked((ulong)(Step > 0 ? Step : -Step));
            ulong count = 1 + (span - 1) / stride;
            if (count > long.MaxValue)
                throw (PyOverflowError)PyErrors.PrepareRaise(
                    new PyOverflowError("Python int too large to convert to C ssize_t"));
            return (long)count;
        }
    }

    /// <summary>与 CPython 一致的 `range(...)` 形式。</summary>
    public override string ToString() =>
        Step == 1 ? $"range({Start}, {Stop})" : $"range({Start}, {Stop}, {Step})";
}

/// <summary>`range` 的迭代器。</summary>
public sealed class PyRangeIter : IPyIterator
{
    private readonly PyRange _range;
    private long _current;
    private bool _started;
    private bool _done;

    /// <summary>为 range 建立迭代器。</summary>
    public PyRangeIter(PyRange range) => _range = range;

    /// <inheritdoc/>
    public bool MoveNext()
    {
        if (_done)
        {
            return false;
        }
        if (!_started)
        {
            _started = true;
            _current = _range.Start;
        }
        else
        {
            // 下一项若越过了 long 的表示边界，必已越过同为 long 的不含终点。
            long next = unchecked(_current + _range.Step);
            if (_range.Step > 0 ? next < _current : next > _current)
            {
                _done = true;
                return false;
            }
            _current = next;
        }
        bool inRange = _range.Step > 0 ? _current < _range.Stop : _current > _range.Stop;
        if (!inRange)
        {
            _done = true;
        }
        return inRange;
    }

    // 仅私有收集器读取；Int128避免宽range计数溢出，预留上限限制提前分配。
    internal int RemainingCapacity()
    {
        if (_done) return 0;
        Int128 step = _range.Step;
        Int128 first = _started ? (Int128)_current + step : _range.Start;
        Int128 span = step > 0 ? (Int128)_range.Stop - first : first - _range.Stop;
        if (span <= 0) return 0;
        Int128 stride = step > 0 ? step : -step;
        Int128 count = (span + stride - 1) / stride;
        return (int)Int128.Min(count, 65536);
    }

    /// <inheritdoc/>
    public object? Current() => _current;
}

/// <summary>`enumerate(iterable, start)` 的迭代器。</summary>
public sealed class PyEnumerateIter : IPyIterator
{
    private readonly IPyIterator _inner;
    private long _index;
    private bool _wide;
    private BigInteger _wideIndex;
    private object? _current;

    /// <summary>包装一个迭代器并记录起始下标。</summary>
    public PyEnumerateIter(IPyIterator inner, long start)
    {
        _inner = inner;
        _index = start;
    }

    internal PyEnumerateIter(IPyIterator inner, BigInteger start)
    {
        _inner = inner;
        _wide = true;
        _wideIndex = start;
    }

    /// <inheritdoc/>
    public bool MoveNext()
    {
        try { return Advance(); }
        catch (PyStopIteration) { return false; }
    }

    private bool Advance()
    {
        // 显式 next 不一定填充内层游标的 Current。保留实际返回的那一项。
        if (!PyToolIterator.TryReadItem(_inner, out var item)) return false;
        _current = item;
        if (_wide)
        {
            _wideIndex++;
        }
        else if (_index == long.MaxValue)
        {
            _wideIndex = (BigInteger)_index + 1;
            _wide = true;
        }
        else
        {
            _index++;
        }
        return true;
    }

    internal bool TryReadTuple(out object? value)
    {
        if (!Advance())
        {
            value = null;
            return false;
        }
        value = Current();
        return true;
    }

    internal object? Next(object? fallback = null, bool hasFallback = false)
    {
        try { return TryReadTuple(out var value) ? value : throw new PyStopIteration(); }
        catch (PyStopIteration) when (hasFallback) { return fallback; }
    }

    /// <inheritdoc/>
    public object? Current() => new PyTuple([CurrentIndex(), CurrentValue()]);
    // 精确游标快路分别读取同一次推进取得的两个分量。
    internal object CurrentIndex() => _wide ? PyInt.Normalize(_wideIndex - 1) : (object)(_index - 1);
    internal object? CurrentValue() => _current;
}

/// <summary>`zip(...)` 的迭代器：每次调用按从左到右的顺序读取一行。</summary>
public sealed class PyZipIter : IPyIterator
{
    private readonly List<IPyIterator> _inputs;
    private object?[] _current = [];

    /// <summary>用各输入的迭代器构造 zip。</summary>
    public PyZipIter(List<IPyIterator> inputs) => _inputs = inputs;

    /// <inheritdoc/>
    public bool MoveNext()
    {
        try
        {
            if (!TryReadRow(out var row)) return false;
            _current = row!;
            return true;
        }
        catch (PyStopIteration)
        {
            return false;
        }
    }

    internal object? Next(object? fallback = null, bool hasFallback = false)
    {
        try
        {
            return TryReadRow(out var row) ? new PyTuple(row!) : throw new PyStopIteration();
        }
        catch (PyStopIteration) when (hasFallback)
        {
            return fallback;
        }
    }

    private bool TryReadRow(out object?[]? row)
    {
        row = null;
        // 某一列的 StopIteration 仅结束本次读取。后续调用仍从第一列开始。
        if (_inputs.Count == 0) return false;
        var values = new object?[_inputs.Count];
        for (int i = 0; i < _inputs.Count; i++)
        {
            // 多个位置可以共享游标；推进下一列前必须保存本次取得的元素。
            if (!PyToolIterator.TryReadItem(_inputs[i], out values[i])) return false;
        }
        row = values;
        return true;
    }

    /// <inheritdoc/>
    public object? Current() => new PyTuple(_current);
}

/// <summary>`reversed(seq)` 的迭代器：先物化序列，再从后往前。</summary>
public sealed class PyReversedIter : IPyIterator
{
    private readonly object?[] _items;
    private int _index;

    /// <summary>用已经物化的元素构造反向迭代器。</summary>
    public PyReversedIter(object?[] items)
    {
        _items = items;
        _index = items.Length;
    }

    /// <inheritdoc/>
    public bool MoveNext()
    {
        if (_index <= 0)
        {
            return false;
        }
        _index--;
        return true;
    }

    /// <inheritdoc/>
    public object? Current() => _items[_index];
}

/// <summary>迭代相关的运行时工具。</summary>
public static partial class PyOps
{
    /// <summary>把迭代器剩余元素全部取出（`list(it)` 等容器构造共用）。</summary>
    internal static object?[] DrainIterator(IPyIterator iterator)
    {
        var items = new List<object?>();
        while (iterator.MoveNext())
        {
            items.Add(iterator.Current());
        }
        return [.. items];
    }

    /// <summary>任意可迭代值的迭代器；不可迭代时抛 <c>TypeError</c>。</summary>
    internal static IPyIterator IteratorOf(object? value) => PyIter.Create(value);
}

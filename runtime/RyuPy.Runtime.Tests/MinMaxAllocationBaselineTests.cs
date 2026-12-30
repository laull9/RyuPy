// Exact test-only baseline of currently eager min/max. No timing or RSS measurements.
using System;
using System.Collections.Generic;
using System.Reflection;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class MinMaxAllocationBaselineTests
{
    private readonly ITestOutputHelper output;
    public MinMaxAllocationBaselineTests(ITestOutputHelper output) => this.output = output;
    private static readonly object?[] DefaultName = ["default"];

    [Fact]
    public void CurrentAllocationAndResultAtActualMinEntry()
    {
        const int warm = 128, calls = 512, rounds = 3;
        object fallback = new object();
        object?[] defaultValues = [fallback];
        foreach (int count in new[] { 0, 1, 8, 4096 })
        {
            var items = new object?[count];
            for (int i = 0; i < count; i++) items[i] = 100000L + i;
            var list = new PyList(items);
            var tuple = new PyTuple(items);
            var range = new PyRange(100000L, 100000L + count, 1);
            foreach (string kind in new[] { "list", "tuple", "range", "borrowed" })
            {
                object?[] Args() =>
                    kind == "borrowed" ? [PyIter.Create(list)] :
                    kind == "list" ? [list] : kind == "tuple" ? [tuple] : [range];

                bool Valid(object? result)
                {
                    if (count == 0) return ReferenceEquals(result, fallback);
                    if (kind == "range") return result is long number && number == 100000L;
                    return ReferenceEquals(result, items[0]);
                }
                object? held = PyOps.CallBuiltin("min", Args(), DefaultName, defaultValues);
                Assert.True(Valid(held));
                object? last = held;
                for (int i = 0; i < warm; i++) last = PyOps.CallBuiltin("min", Args(), DefaultName, defaultValues);
                GC.KeepAlive(last);
                for (int r = 0; r < rounds; r++)
                {
                    // Every fresh borrowed cursor/argument array is prepared outside the measured interval.
                    // The measured entry itself still executes the actual public call and comparison.
                    var provided = new object?[calls][];
                    for (int i = 0; i < calls; i++) provided[i] = Args();
                    int thread = Environment.CurrentManagedThreadId, matched = 0;
                    long before = GC.GetAllocatedBytesForCurrentThread();
                    for (int i = 0; i < calls; i++)
                    {
                        last = PyOps.CallBuiltin("min", provided[i], DefaultName, defaultValues);
                        if (Valid(last)) matched++;
                    }
                    long amount = GC.GetAllocatedBytesForCurrentThread() - before;
                    Assert.Equal(thread, Environment.CurrentManagedThreadId);
                    Assert.Equal(calls, matched);
                    Assert.True(amount >= 0);
                    Assert.True(Valid(last)); Assert.True(Valid(held));
                    Assert.Equal(count, list.Count); Assert.Equal(count, tuple.Length);
                    for (int i = 0; i < count; i++)
                    {
                        Assert.Same(items[i], list.Items[i]);
                        Assert.Same(items[i], tuple.Items[i]);
                    }
                    if (kind == "borrowed")
                        foreach (object?[] args in provided) Assert.False(Assert.IsAssignableFrom<IPyIterator>(args[0]).MoveNext());
                    GC.KeepAlive(held); GC.KeepAlive(last);
                    output.WriteLine($"MINMAX_BASELINE {kind}-{count} warm={warm} calls={calls} round={r} bytes={amount} bytes_per_call={amount / (double)calls:R}");
                }
            }
        }
    }

    [Fact]
    public void NumericAndBooleanNativeBackingAndObjectIdentityReceipt()
    {
        var raw = typeof(PyList).GetField("_items", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var numeric = typeof(PyList).GetField("_numeric", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var boolean = typeof(PyList).GetField("_booleans", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var values = Assert.IsType<PyList>(PyNumericListOps.Create());
        PyNumericListOps.AppendF64(values, 4.25);
        PyNumericListOps.AppendF64(values, 1.25);
        object existing = 3.75;
        values.Append(existing);
        Assert.Null(raw.GetValue(values)); Assert.NotNull(numeric.GetValue(values));
        object? original = values.GetItem(1);
        object? best = PyOps.CallBuiltin("min", [values], [], []);
        Assert.Same(original, best);
        Assert.Null(numeric.GetValue(values)); Assert.NotNull(raw.GetValue(values));
        Assert.Same(original, values.Items[1]); Assert.Same(existing, values.Items[2]);
        output.WriteLine("MINMAX_BACKING direct_numeric original_slot_same=True raw=True numeric=False");
        
        var direct = Assert.IsType<PyList>(PyOps.Binary(PyOps.Mul, new PyList([true]), 8L));
        Assert.Null(raw.GetValue(direct)); Assert.NotNull(boolean.GetValue(direct));
        object? flag = direct.GetItem(0);
        Assert.Same(flag, PyOps.CallBuiltin("max", [direct], [], []));
        Assert.Null(boolean.GetValue(direct)); Assert.NotNull(raw.GetValue(direct));
        Assert.Same(flag, direct.Items[0]);
        output.WriteLine("MINMAX_BACKING direct_boolean original_slot_same=True raw=True boolean=False");

        var borrowed = Assert.IsType<PyList>(PyOps.Binary(PyOps.Mul, new PyList([true]), 8L));
        Assert.Null(raw.GetValue(borrowed)); Assert.NotNull(boolean.GetValue(borrowed));
        object? borrowedFlag = borrowed.GetItem(0);
        var cursor = PyIter.Create(borrowed);
        Assert.Same(borrowedFlag, PyOps.CallBuiltin("min", [cursor], [], []));
        Assert.Null(raw.GetValue(borrowed)); Assert.NotNull(boolean.GetValue(borrowed));
        Assert.False(cursor.MoveNext());
        output.WriteLine("MINMAX_BACKING borrowed_boolean original_slot_same=True raw=False boolean=True");
    }

    [Fact]
    public void LiveKeyFailureIdentityAndRemainingBorrowedCursor()
    {
        object four = 4L, three = 3L, two = 2L, one = 1L;
        var list = new PyList([four, three, two, one]);
        var cursor = PyIter.Create(list);
        var keyMarker = new PyValueError("key marker");
        var seen = new List<object?>();
        var key = PyNativeFunctions.Create("key", ["value"], [null], 1, args =>
        {
            seen.Add(args[0]);
            if (ReferenceEquals(args[0], three)) throw keyMarker;
            return args[0];
        });
        Assert.Same(keyMarker, Assert.Throws<PyValueError>(() => PyOps.CallBuiltin("min", [cursor], ["key"], [key])));
        Assert.Equal(new object?[] { four, three }, seen);
        Assert.True(cursor.MoveNext()); Assert.Same(two, cursor.Current());
        Assert.True(cursor.MoveNext()); Assert.Same(one, cursor.Current());
        Assert.False(cursor.MoveNext());
        Assert.Equal(new object?[] { four, three, two, one }, list.Items);
        output.WriteLine("MINMAX_LIVE key_marker_same=True key_calls=2 remaining_positional_identity=True");
    }
}

// Test-only exact sorted baseline. Current-thread managed allocation, not time, RSS or profiling.
using System;
using System.Collections.Generic;
using System.Reflection;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class SortedAllocationBaselineTests
{
    private readonly ITestOutputHelper output;
    public SortedAllocationBaselineTests(ITestOutputHelper output) => this.output = output;

    private sealed class PairCapture(int size)
    {
        internal readonly object?[] Seen = new object?[size];
        internal int Count;
        internal object? Key(object?[] args)
        {
            var item = (PyTuple)args[0]!;
            Seen[Count++] = item;
            return item.Items[1];
        }
    }

    private sealed record Shape(string Name, object Source, object?[] Args,
        object?[] Names, object?[] Values, object?[] Expected, object?[] Original,
        object?[]? Keys, PairCapture? Capture);

    private static PyList Sorted(Shape shape)
    {
        if (shape.Capture is { } c) c.Count = 0;
        return (PyList)PyOps.CallBuiltin("sorted", shape.Args, shape.Names, shape.Values)!;
    }

    private static void Validate(Shape shape, PyList result, bool useCapture)
    {
        int count = shape.Expected.Length;
        Assert.Equal(count, result.Count);
        Assert.Equal(count, result.Items.Capacity);
        if (shape.Source is PyList source)
        {
            Assert.NotSame(source, result);
            Assert.NotSame(source.Items, result.Items);
            for (int i = 0; i < count; i++) Assert.Same(shape.Original[i], source.Items[i]);
        }
        if (shape.Source is PyTuple tuple)
        {
            for (int i = 0; i < count; i++) Assert.Same(shape.Original[i], tuple.Items[i]);
        }
        if (shape.Source is PyDictView view)
        {
            Assert.False(view.UseLayoutProtocol);
            Assert.Equal(count, view.Count);
            for (int i = 0; i < count; i++) Assert.Same(shape.Original[i], view.Dict.Get(shape.Keys![i]));
        }
        if (shape.Capture is { } capture && useCapture)
            Assert.Equal(count < 2 ? 0 : count, capture.Count); // existing singleton boundary
        for (int i = 0; i < count; i++)
        {
            if (shape.Capture is { } pairCapture)
            {
                var pair = Assert.IsType<PyTuple>(result.Items[i]);
                Assert.Same(shape.Keys![count - i - 1], pair.Items[0]);
                Assert.Same(shape.Expected[i], pair.Items[1]);
                if (useCapture && count >= 2) Assert.Same(pairCapture.Seen[count - i - 1], pair);
            }
            else Assert.Same(shape.Expected[i], result.Items[i]);
        }
    }

    private static bool Endpoints(Shape shape, PyList result)
    {
        int count = shape.Expected.Length;
        if (result.Count != count || result.Items.Capacity != count) return false;
        if (count == 0) return true;
        if (shape.Capture is { } c)
        {
            var first = (PyTuple)result.Items[0]!;
            var last = (PyTuple)result.Items[count - 1]!;
            if (c.Count != (count < 2 ? 0 : count)) return false;
            if (count >= 2 && (!ReferenceEquals(first, c.Seen[count - 1])
                               || !ReferenceEquals(last, c.Seen[0]))) return false;
            return ReferenceEquals(first.Items[1], shape.Expected[0])
                && ReferenceEquals(last.Items[1], shape.Expected[count - 1]);
        }
        return ReferenceEquals(result.Items[0], shape.Expected[0])
            && ReferenceEquals(result.Items[count - 1], shape.Expected[count - 1]);
    }

    [Fact]
    public void CurrentAllocationAndCapacityAtActualSortedEntry()
    {
        const int warm = 128, calls = 512, rounds = 3;
        var shapes = new List<Shape>();
        foreach (int count in new[] { 0, 1, 8, 4096 })
        {
            var original = new object?[count];
            var expected = new object?[count];
            var keys = new object?[count];
            var dict = new PyDict();
            for (int i = 0; i < count; i++)
            {
                original[i] = 100000L + count - i;
                expected[count - i - 1] = original[i];
                keys[i] = 900000L + i;
                dict.Set(keys[i], original[i]);
            }
            var list = new PyList(original);
            var tuple = new PyTuple(original);
            var values = new PyDictView(dict, PyDictViewKind.Values);
            var items = new PyDictView(dict, PyDictViewKind.Items);
            var pairCapture = new PairCapture(count);
            var key = PyNativeFunctions.Create("pair_key", ["item"], [null], 1, pairCapture.Key);
            shapes.Add(new Shape($"list-{count}", list, [list], [], [], expected, original, null, null));
            shapes.Add(new Shape($"tuple-{count}", tuple, [tuple], [], [], expected, original, null, null));
            shapes.Add(new Shape($"dictvalues-{count}", values, [values], [], [], expected, original, keys, null));
            shapes.Add(new Shape($"dictitems-{count}", items, [items], ["key"], [key], expected, original, keys, pairCapture));
        }
        foreach (Shape shape in shapes)
        {
            PyList held = Sorted(shape);
            Validate(shape, held, true);
            PyList another = Sorted(shape);
            Validate(shape, another, true);
            Validate(shape, held, false);
            Assert.NotSame(held, another);
            Assert.NotSame(held.Items, another.Items);
            PyList last = held;
            for (int i = 0; i < warm; i++) last = Sorted(shape);
            GC.KeepAlive(last);
            for (int round = 0; round < rounds; round++)
            {
                int thread = Environment.CurrentManagedThreadId;
                int valid = 0;
                long before = GC.GetAllocatedBytesForCurrentThread();
                for (int i = 0; i < calls; i++)
                {
                    last = Sorted(shape);
                    if (Endpoints(shape, last)) valid++;
                }
                long amount = GC.GetAllocatedBytesForCurrentThread() - before;
                Assert.Equal(thread, Environment.CurrentManagedThreadId);
                Assert.Equal(calls, valid);
                Assert.True(amount >= 0);
                Validate(shape, last, true);
                Validate(shape, held, false);
                GC.KeepAlive(held);
                GC.KeepAlive(last);
                output.WriteLine($"SORTED_BASELINE {shape.Name} warm={warm} calls={calls} round={round} bytes={amount} bytes_per_call={amount / (double)calls:R} capacity={last.Items.Capacity}");
            }
        }
    }

    private static PyList SortedValue(object source, object?[]? names = null, object?[]? values = null) =>
        (PyList)PyOps.CallBuiltin("sorted", [source], names ?? [], values ?? [])!;

    [Fact]
    public void NumericAndBooleanSourcesRetainOriginalObjectMaterialization()
    {
        var numbers = Assert.IsType<PyList>(PyNumericListOps.Create());
        PyNumericListOps.AppendF64(numbers, 4.25);
        PyNumericListOps.AppendF64(numbers, 1.25);
        object existing = 3.75;
        numbers.Append(existing);
        object? first = numbers.GetItem(0);
        var rawField = typeof(PyList).GetField("_items", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var numericField = typeof(PyList).GetField("_numeric", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var boolField = typeof(PyList).GetField("_booleans", BindingFlags.Instance | BindingFlags.NonPublic)!;
        Assert.Null(rawField.GetValue(numbers)); Assert.NotNull(numericField.GetValue(numbers));
        var ordered = SortedValue(numbers);
        Assert.NotNull(rawField.GetValue(numbers)); Assert.Null(numericField.GetValue(numbers));
        Assert.Equal(3, ordered.Items.Capacity);
        Assert.NotSame(numbers.Items, ordered.Items);
        Assert.Same(numbers.Items[1], ordered.Items[0]);
        Assert.Same(existing, numbers.Items[2]); Assert.Same(existing, ordered.Items[1]);
        Assert.Same(first, numbers.Items[0]); Assert.Same(first, ordered.Items[2]);
        var source = Assert.IsType<PyList>(PyOps.Binary(PyOps.Mul, new PyList([true]), 8L));
        Assert.Null(rawField.GetValue(source)); Assert.NotNull(boolField.GetValue(source));
        var bools = SortedValue(source);
        Assert.NotNull(rawField.GetValue(source)); Assert.Null(boolField.GetValue(source));
        Assert.Equal(8, bools.Items.Capacity);
        Assert.NotSame(source.Items, bools.Items);
        for (int i = 0; i < 8; i++)
        {
            Assert.Same(source.Items[i], bools.Items[i]);
            Assert.True(Assert.IsType<bool>(bools.Items[i]));
        }
    }

    [Fact]
    public void SnapshotPrecedesTruthAndKeyReentryAndDoesNotAliasResult()
    {
        object three = 3L, one = 1L, two = 2L, ten = 10L, four = 4L;
        var source = new PyList([three, one, two]);
        var events = new List<object?>();
        var reverseClass = new PyClass("SortedReverse");
        reverseClass.SetAttr("__bool__", PyNativeFunctions.Create("__bool__", ["self"], [null], 1, _ =>
        {
            events.Add("reverse");
            source.Items[0] = ten; source.Append(four);
            return true;
        }));
        var reverse = new PyInstance(reverseClass);
        var key = PyNativeFunctions.Create("key", ["value"], [null], 1, args =>
        {
            events.Add(args[0]);
            if (ReferenceEquals(args[0], three))
            {
                var nested = SortedValue(source);
                Assert.Equal(new object?[] { one, two, four, ten }, nested.Items);
                Assert.NotSame(source.Items, nested.Items);
            }
            return args[0];
        });
        var result = SortedValue(source, ["key", "reverse"], [key, reverse]);
        Assert.Equal(new object?[] { "reverse", three, one, two }, events);
        Assert.Equal(3, result.Items.Capacity);
        Assert.Same(three, result.Items[0]); Assert.Same(two, result.Items[1]); Assert.Same(one, result.Items[2]);
        result.Items[0] = one;
        Assert.Equal(new object?[] { ten, one, two, four }, source.Items);
    }

    [Fact]
    public void KeyFailureIdentityAndInputSlotsRemain()
    {
        var source = new PyList([9L, 1L, 4L]);
        var marker = new PyValueError("sorted key marker");
        var seen = new List<object?>();
        var key = PyNativeFunctions.Create("key", ["value"], [null], 1, args =>
        {
            seen.Add(args[0]);
            if (seen.Count == 2) throw marker;
            return args[0];
        });
        Assert.Same(marker, Assert.Throws<PyValueError>(() => SortedValue(source, ["key"], [key])));
        Assert.Equal(new object?[] { 9L, 1L }, seen);
        Assert.Equal(new object?[] { 9L, 1L, 4L }, source.Items);
    }
}

public partial class PyUnpackExTests
{
    [Fact]
    public void SortedOrdinaryHintCompactsOnlyFinalReturnCapacity()
    {
        int hint = 0, next = 0;
        var iterator = User(() => next++ < 2 ? (object?)3L : throw new PyStopIteration(),
            _ => throw new PyAssertionError("do not re-iterate"));
        var source = User(() => throw new PyAssertionError("source is not cursor"), _ => iterator);
        source.Class.SetAttr("__length_hint__", Fn("hint", (_, _, _, _) => { hint++; return 8193L; }));
        var result = Assert.IsType<PyList>(PyOps.CallBuiltin("sorted", [source], [], []));
        Assert.Equal(1, hint); Assert.Equal(3, next);
        Assert.Equal(new object?[] { 3L, 3L }, result.Items);
        Assert.Equal(2, result.Items.Capacity);
    }
}

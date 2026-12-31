// Direct existing SortBy managed allocation baseline, no timing or runtime instrumentation.
using System;
using System.Collections.Generic;
using System.Linq;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PySortMonotoneBaselineTests
{
    private readonly ITestOutputHelper output;
    public PySortMonotoneBaselineTests(ITestOutputHelper output) => this.output = output;

    private sealed class Capture(int size)
    {
        internal readonly object?[] Seen = new object?[size];
        internal int Count;
        internal object? Key(object? value)
        {
            Seen[Count++] = value;
            return ((PyTuple)value!).Items[0];
        }
    }

    private static object? KeyValue(object? value, bool keyed) =>
        keyed ? ((PyTuple)value!).Items[0] : value;

    private void Measure(int count, string shape, bool keyed)
    {
        bool reverse = shape == "reverse";
        bool doubles = shape == "double-fallback";
        long state = 17;
        var original = new object?[count];
        for (int i = 0; i < count; i++)
        {
            state = (state * 7919 + 13) % 1009;
            long number = shape switch
            {
                "reverse" => 100000L + (count - 1 - i) / 2,
                "ties" => 100000L,
                "random" => 100000L + state,
                "late" when i == count - 1 => 99999L,
                _ => 100000L + i / 2,
            };
            object raw = doubles ? (object)(double)number : number;
            original[i] = keyed ? new PyTuple([raw, (long)i]) : raw;
        }
        // Test-only stable CLR order of exact finite numeric keys, outside allocation window.
        Func<object?, double> compareKey = item => Convert.ToDouble(KeyValue(item, keyed));
        object?[] expected = (reverse ? original.OrderByDescending(compareKey) : original.OrderBy(compareKey)).ToArray();
        var working = new List<object?>(original);
        int initialCapacity = working.Capacity;
        var capture = new Capture(count);
        Func<object?, object?>? key = keyed ? capture.Key : null;
        void Reset()
        {
            for (int i = 0; i < count; i++) working[i] = original[i];
            capture.Count = 0;
        }
        void Validate()
        {
            Assert.Equal(count, working.Count);
            Assert.Equal(initialCapacity, working.Capacity);
            Assert.Equal(keyed && count >= 2 ? count : 0, capture.Count);
            for (int i = 0; i < count; i++)
            {
                Assert.Same(expected[i], working[i]);
                if (keyed && count >= 2) Assert.Same(original[i], capture.Seen[i]);
            }
        }
        const int warm = 32, calls = 64, rounds = 3;
        for (int i = 0; i < warm; i++)
        {
            Reset();
            PySort.SortBy(working, reverse, key);
            Validate();
        }
        for (int round = 0; round < rounds; round++)
        {
            long total = 0;
            int thread = Environment.CurrentManagedThreadId;
            for (int i = 0; i < calls; i++)
            {
                Reset();
                long before = GC.GetAllocatedBytesForCurrentThread();
                PySort.SortBy(working, reverse, key);
                long after = GC.GetAllocatedBytesForCurrentThread();
                total += after - before;
                Validate();
            }
            Assert.Equal(thread, Environment.CurrentManagedThreadId);
            Assert.True(total >= 0);
            GC.KeepAlive(original);
            GC.KeepAlive(expected);
            GC.KeepAlive(working);
            output.WriteLine($"MONOTONE_SORT_BASELINE shape={shape} count={count} keyed={keyed} warm={warm} calls={calls} round={round} allocated={total} bytes_per_call={total / (double)calls:R} capacity={working.Capacity}");
        }
    }

    [Fact]
    public void CurrentDirectSortAllocationAndStableReferences()
    {
        foreach (int count in new[] { 32, 33, 4096 })
            foreach (string shape in new[] { "ordered", "reverse", "ties", "late", "random", "double-fallback" })
                foreach (bool keyed in new[] { false, true })
                    Measure(count, shape, keyed);
    }

    [Fact]
    public void ExistingSingletonKeyOmissionAndThrownIdentityStayVisible()
    {
        object retained = 100000L;
        int calls = 0;
        var singleton = new List<object?> { retained };
        PySort.SortBy(singleton, false, value => { calls++; return value; });
        Assert.Equal(0, calls);
        Assert.Same(retained, singleton[0]);
        var empty = new List<object?>();
        PySort.SortBy(empty, false, value => { calls++; return value; });
        Assert.Equal(0, calls);
        object another = 100001L;
        var values = new List<object?> { retained, another };
        var marker = new PyValueError("sort-key-identity");
        Assert.Same(marker, Assert.Throws<PyValueError>(() => PySort.SortBy(values, false, _ => throw marker)));
        Assert.Same(retained, values[0]);
        Assert.Same(another, values[1]);
    }
}

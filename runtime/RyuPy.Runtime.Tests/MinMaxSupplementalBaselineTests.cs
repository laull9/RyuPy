// Test-only controls before changing any eager min/max implementation.
using System;
using System.Collections.Generic;
using System.Reflection;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class MinMaxSupplementalBaselineTests
{
    private readonly ITestOutputHelper output;
    public MinMaxSupplementalBaselineTests(ITestOutputHelper output) => this.output = output;

    [Fact]
    public void DirectTupleHostArrayMutationOldSnapshotIsPreserved()
    {
        object five = 5L, one = 1L, two = 2L, zero = 0L;
        var tuple = new PyTuple([five, one, two]);
        var seen = new List<object?>();
        var key = PyNativeFunctions.Create("key", ["value"], [null], 1, args =>
        {
            seen.Add(args[0]);
            if (ReferenceEquals(args[0], five)) tuple.Items[1] = zero;
            return args[0];
        });
        // Host-only array mutation is not a Python tuple feature. Keep old public CLR behavior.
        object? result = PyOps.CallBuiltin("min", [tuple], ["key"], [key]);
        Assert.Same(one, result);
        Assert.Equal(new object?[] { five, one, two }, seen);
        Assert.Same(zero, tuple.Items[1]);
        output.WriteLine("MINMAX_TUPLE_HOST_SNAPSHOT original_result=True original_slots_seen=True host_array_changed=True");
    }

    [Fact]
    public void ExactNativeBackingAtEachRealKeyInvocation()
    {
        var raw = typeof(PyList).GetField("_items", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var numeric = typeof(PyList).GetField("_numeric", BindingFlags.Instance | BindingFlags.NonPublic)!;
        var boolean = typeof(PyList).GetField("_booleans", BindingFlags.Instance | BindingFlags.NonPublic)!;
        foreach (bool borrowed in new[] { false, true })
        {
            foreach (bool number in new[] { false, true })
            {
                PyList source;
                if (number)
                {
                    source = Assert.IsType<PyList>(PyNumericListOps.Create());
                    PyNumericListOps.AppendF64(source, 4.25);
                    object existing = 1.25;
                    source.Append(existing);
                    PyNumericListOps.AppendF64(source, 3.75);
                }
                else
                    source = Assert.IsType<PyList>(PyOps.Binary(PyOps.Mul, new PyList([true]), 3L));

                Assert.Null(raw.GetValue(source));
                Assert.NotNull((number ? numeric : boolean).GetValue(source));
                object? original = source.GetItem(number ? 1 : 0);
                var seen = new List<object?>();
                bool expectedRaw = number || !borrowed;
                object input = borrowed ? PyIter.Create(source) : source;
                var key = PyNativeFunctions.Create("key", ["value"], [null], 1, args =>
                {
                    seen.Add(args[0]);
                    Assert.Equal(expectedRaw, raw.GetValue(source) is not null);
                    Assert.Null(numeric.GetValue(source));
                    Assert.Equal(!expectedRaw, boolean.GetValue(source) is not null);
                    return args[0];
                });
                Assert.Same(original, PyOps.CallBuiltin("min", [input], ["key"], [key]));
                Assert.Equal(3, seen.Count);
                Assert.Same(original, seen[number ? 1 : 0]);
                Assert.Equal(expectedRaw, raw.GetValue(source) is not null);
                if (borrowed) Assert.False(Assert.IsAssignableFrom<IPyIterator>(input).MoveNext());
                output.WriteLine($"MINMAX_KEY_BACKING borrowed={borrowed} numeric={number} raw_during_key={expectedRaw} calls={seen.Count} original_identity=True");
            }
        }
    }

    [Fact]
    public void EmptySelectedObjectsKeepRawFallbackAndDoNotCallInvalidKey()
    {
        object fallback = new object();
        object invalid = new object();
        var list = new PyList();
        var tuple = new PyTuple([]);
        var range = new PyRange(0, 0, 1);
        foreach (object input in new object[] { list, tuple, range, PyIter.Create(list), PyIter.Create(tuple), PyIter.Create(range) })
        {
            Assert.Same(fallback, PyOps.CallBuiltin("min", [input], ["default", "key"], [fallback, invalid]));
            Assert.Same(fallback, PyOps.CallBuiltin("max", [input], ["default", "key"], [fallback, invalid]));
        }
        output.WriteLine("MINMAX_EMPTY fallback_identity=True invalid_key_not_called=True");
    }
}

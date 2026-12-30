// Test-only exact-product baseline. Direct managed allocation; no timing, profiler, or RSS.
using System;
using System.Collections.Generic;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class JoinAllocationBaselineTests
{
    private readonly ITestOutputHelper output;
    public JoinAllocationBaselineTests(ITestOutputHelper output) => this.output = output;

    private sealed record Shape(string Name, object?[] Args, string Expected, string? Same);
    private static string Join(Shape shape) =>
        (string)PyOps.CallMethod("|", "join", shape.Args, [], [])!;

    [Fact]
    public void AllocationAndRetainedResultsAcrossActualJoinShapes()
    {
        const int warm = 512, calls = 2048, rounds = 3;
        string sample = new string(['p', 'i', 'e', 'c', 'e']);
        var shapes = new List<Shape>();
        foreach (int count in new[] { 0, 1, 8, 4096 })
        {
            var items = new object?[count];
            var words = new string[count];
            for (int i = 0; i < count; i++)
            {
                words[i] = i % 2 == 0 ? sample : "q";
                items[i] = words[i];
            }
            string expected = string.Join("|", words);
            string? same = count == 0 ? string.Empty : count == 1 ? sample : null;
            shapes.Add(new Shape($"list-{count}", [new PyList(items)], expected, same));
            shapes.Add(new Shape($"tuple-{count}", [new PyTuple(items)], expected, same));
        }

        // Use the existing genuine ordinary str-derived construction, not a fabricated layout.
        var cls = (PyClass)PyOps.MakeClass("JoinText", [PyType.Get("str")], null);
        PyOps.FinalizeOrdinaryClass(cls);
        object derived = cls.Invoke(["derived"], [], [])!;
        Assert.Same(cls, PyObject.TypeOf(derived));
        foreach (int position in new[] { 0, 7 })
        {
            var items = new object?[8];
            var words = new string[8];
            for (int i = 0; i < items.Length; i++)
            {
                items[i] = i == position ? derived : sample;
                words[i] = i == position ? "derived" : sample;
            }
            string expected = string.Join("|", words);
            shapes.Add(new Shape($"list-mixed-{position}", [new PyList(items)], expected, null));
            shapes.Add(new Shape($"tuple-mixed-{position}", [new PyTuple(items)], expected, null));
        }

        foreach (Shape shape in shapes)
        {
            string held = Join(shape);
            string second = Join(shape);
            Assert.Equal(shape.Expected, held);
            Assert.Equal(shape.Expected, second);
            if (shape.Same is { } same)
            {
                Assert.Same(same, held);
                Assert.Same(same, second);
            }
            else Assert.NotSame(held, second);
            string last = held;
            for (int index = 0; index < warm; index++) last = Join(shape);
            GC.KeepAlive(last);

            for (int round = 0; round < rounds; round++)
            {
                int thread = Environment.CurrentManagedThreadId;
                int valid = 0;
                long before = GC.GetAllocatedBytesForCurrentThread();
                for (int index = 0; index < calls; index++)
                {
                    last = Join(shape);
                    if (string.Equals(last, shape.Expected, StringComparison.Ordinal)
                        && (shape.Same is null || ReferenceEquals(shape.Same, last))) valid++;
                }
                long amount = GC.GetAllocatedBytesForCurrentThread() - before;
                Assert.Equal(thread, Environment.CurrentManagedThreadId);
                Assert.Equal(calls, valid);
                Assert.True(amount >= 0);
                Assert.Equal(shape.Expected, last);
                Assert.Equal(shape.Expected, held);
                GC.KeepAlive(last);
                GC.KeepAlive(held);
                output.WriteLine($"JOIN_BASELINE {shape.Name} warm={warm} calls={calls} round={round} bytes={amount} bytes_per_call={amount / (double)calls:R}");
            }
            GC.KeepAlive(shape.Args);
        }
    }

    private static string JoinValue(object value) =>
        (string)PyOps.CallMethod("|", "join", [value], [], [])!;

    [Fact]
    public void ExactSequenceErrorsAndSavedResults()
    {
        string text = new string(['r','a','w']);
        var list = new PyList([text]);
        var alias = list;
        string held = JoinValue(list);
        Assert.Same(text, held);
        alias.Append("old");
        string first = JoinValue(alias);
        alias.Items[0] = "new";
        Assert.Equal("raw|old", first);
        Assert.Equal("new|old", JoinValue(list));
        Assert.Same(text, held);
        Assert.Equal("sequence item 0: expected str instance, NoneType found",
            Assert.Throws<PyTypeError>(() => JoinValue(new PyList([PyNone.Instance, "ok"]))).Message);
        Assert.Equal("sequence item 2: expected str instance, int found",
            Assert.Throws<PyTypeError>(() => JoinValue(new PyList(["a", "b", 9L, PyNone.Instance]))).Message);
        Assert.Equal("sequence item 1: expected str instance, int found",
            Assert.Throws<PyTypeError>(() => JoinValue(new PyTuple(["a", 9L]))).Message);
    }

    [Fact]
    public void ActualJoinPreservesSplitSurrogateAndSingleton()
    {
        string high = new string((char)0xd83d, 1);
        string low = new string((char)0xde00, 1);
        string pair = (string)PyOps.CallMethod("", "join", [new PyList([high, low])], [], [])!;
        Assert.Equal(2L, PyText.Length(pair));
        Assert.False(PyHash.Equal(pair, "😀"));
        Assert.Same(pair, PyOps.CallMethod("", "join", [new PyList([pair])], [], []));
        string result = (string)PyOps.CallMethod("", "join", [new PyList([pair, "😀"])], [], [])!;
        Assert.Equal(3L, PyText.Length(result));
        Assert.Equal((char)0xd83d, PyText.At(result, 0)[0]);
        Assert.Equal((char)0xde00, PyText.At(result, 1)[0]);
        Assert.Equal("😀", PyText.At(result, 2));
    }
}

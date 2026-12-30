// Test-only exact-product baseline. Records current managed-thread allocation only, not time or RSS.
using System;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class BinderListBaselineTests
{
    private readonly ITestOutputHelper output;
    public BinderListBaselineTests(ITestOutputHelper output) => this.output = output;

    private sealed record Shape(string Name, PySignature Signature, object?[] Args,
        string[] Names, object?[] Values, object?[] Defaults, bool Fast,
        int Tail, string? Extra);

    private static object?[] Bind(Shape s) => PyBinder.Bind(s.Signature, s.Args, s.Names, s.Values, s.Defaults);

    private static void Validate(Shape s, object?[] actual, object marker, object other)
    {
        Assert.Same(marker, actual[0]);
        if (s.Fast) Assert.Same(s.Args, actual);
        else Assert.NotSame(s.Args, actual);
        if (s.Tail < 0)
        {
            Assert.Equal(2, actual.Length);
            Assert.Same(other, actual[1]);
            return;
        }
        Assert.Equal(5, actual.Length);
        Assert.Same(other, actual[1]);
        var tail = Assert.IsType<PyTuple>(actual[2]);
        Assert.Equal(s.Tail, tail.Length);
        if (s.Tail != 0) Assert.Same(marker, tail.Items[0]);
        Assert.Same(marker, actual[3]);
        var kw = Assert.IsType<PyDict>(actual[4]);
        Assert.Equal(s.Extra is null ? 0 : 1, kw.Count);
        if (s.Extra is { } name) Assert.Same(other, kw.Get(name));
    }

    [Fact]
    public void CurrentAllocationAndReturnOwnershipByShape()
    {
        const int warm = 4096, count = 16384, rounds = 3;
        object marker = new object(), other = new object();
        var simple = PySignature.Create("f", ["a", "b"], ["pos", "pos"], ["0", "0"]);
        var kwonly = PySignature.Create("f", ["a", "b"], ["posonly", "kwonly"], ["0", "0"]);
        var variadic = PySignature.Create("f", ["a", "b", "tail", "k", "kw"],
            ["posonly", "pos", "varpos", "kwonly", "varkw"], ["0", "0", "0", "1", "0"]);
        object?[] defaults = [null, null, null, marker, null];
        Shape[] shapes =
        [
            new("simple-fast", simple, [marker, other], [], [], [], true, -1, null),
            new("ordinary-keyword", simple, [marker], ["b"], [other], [], false, -1, null),
            new("keyword-only", kwonly, [marker], ["b"], [other], [], false, -1, null),
            new("variadic-empty", variadic, [marker, other], [], [], defaults, false, 0, null),
            new("variadic-pos", variadic, [marker, other, marker], [], [], defaults, false, 1, null),
            new("variadic-kw", variadic, [marker, other], ["tag"], [other], defaults, false, 0, "tag"),
            new("variadic-both", variadic, [marker, other, marker], ["a"], [other], defaults, false, 1, "a"),
        ];
        foreach (var shape in shapes)
        {
            var before = Bind(shape); Validate(shape, before, marker, other);
            var next = Bind(shape); Validate(shape, next, marker, other);
            if (!shape.Fast) Assert.NotSame(before, next);
            if (shape.Tail >= 0)
            {
                Assert.NotSame(before[2], next[2]); Assert.NotSame(before[4], next[4]);
                Assert.IsType<PyDict>(next[4]).Set("mutation", marker);
                Assert.False(Assert.IsType<PyDict>(before[4]).TryGet("mutation", out _));
            }
            object?[]? last = null;
            for (int i = 0; i < warm; i++) last = Bind(shape);
            GC.KeepAlive(last);
            for (int round = 0; round < rounds; round++)
            {
                int thread = Environment.CurrentManagedThreadId;
                int valid = 0;
                long initial = GC.GetAllocatedBytesForCurrentThread();
                for (int i = 0; i < count; i++)
                {
                    last = Bind(shape);
                    if (ReferenceEquals(last[0], marker) && ReferenceEquals(last[1], other))
                        valid++;
                }
                long bytes = GC.GetAllocatedBytesForCurrentThread() - initial;
                Assert.Equal(thread, Environment.CurrentManagedThreadId);
                Assert.Equal(count, valid);
                Assert.True(bytes >= 0);
                Assert.NotNull(last); Validate(shape, last!, marker, other);
                GC.KeepAlive(last);
                output.WriteLine($"BINDER_BASELINE {shape.Name} warm={warm} calls={count} round={round} bytes={bytes} bytes_per_call={bytes / (double)count:R}");
            }
            Validate(shape, before, marker, other);
            GC.KeepAlive(before);
        }
    }

    [Fact]
    public void LiveDefaultLookupAndHeldReturnAreNotFrozen()
    {
        object marker = new object(), other = new object(), third = new object();
        var signature = PySignature.Create("f", ["a", "b", "k"], ["posonly", "pos", "kwonly"], ["0", "1", "1"]);
        var f = new PyFunction("f", signature, (self, a, k, v) => PyBinder.Bind(signature, a, k, v, self.Defaults),
            [null, marker, marker]);
        var old = Assert.IsType<PyTuple>(PyObject.GetAttr(f, "__defaults__"));
        var keywords = Assert.IsType<PyDict>(PyObject.GetAttr(f, "__kwdefaults__"));
        var first = Assert.IsType<object?[]>(f.Invoke([other], [], []));
        Assert.Same(other, first[0]); Assert.Same(marker, first[1]); Assert.Same(marker, first[2]);
        PyObject.SetAttr(f, "__defaults__", new PyTuple([third]));
        keywords.Set("k", other);
        var second = Assert.IsType<object?[]>(f.Invoke([marker], [], []));
        Assert.NotSame(first, second); Assert.Same(third, second[1]); Assert.Same(other, second[2]);
        Assert.Same(marker, old.Items[0]); Assert.Same(marker, first[1]); Assert.Same(marker, first[2]);
        Assert.Same(keywords, PyObject.GetAttr(f, "__kwdefaults__"));
    }

    [Fact]
    public void ExactOldEmptyBackingIdentity()
    {
        object marker = new object(), other = new object();
        var signature = PySignature.Create("f", ["a", "b", "tail", "k", "kw"],
            ["posonly", "pos", "varpos", "kwonly", "varkw"], ["0", "0", "0", "1", "0"]);
        object?[] defaults = [null, null, null, marker, null];
        object?[][] empty =
        [
            PyBinder.Bind(signature, [marker, other], [], [], defaults),
            PyBinder.Bind(signature, [other, marker], [], [], defaults),
            PyBinder.Bind(signature, [marker, marker], [], [], defaults)
        ];
        object?[][] nonempty =
        [
            PyBinder.Bind(signature, [marker, other, marker], [], [], defaults),
            PyBinder.Bind(signature, [other, marker, other], [], [], defaults)
        ];
        var e0 = Assert.IsType<PyTuple>(empty[0][2]);
        var e1 = Assert.IsType<PyTuple>(empty[1][2]);
        var e2 = Assert.IsType<PyTuple>(empty[2][2]);
        var n0 = Assert.IsType<PyTuple>(nonempty[0][2]);
        var n1 = Assert.IsType<PyTuple>(nonempty[1][2]);
        Assert.Empty(e0.Items); Assert.Empty(e1.Items); Assert.Empty(e2.Items);
        Assert.Same(marker, Assert.Single(n0.Items)); Assert.Same(other, Assert.Single(n1.Items));
        Assert.NotSame(empty[0], empty[1]); Assert.NotSame(empty[0], empty[2]); Assert.NotSame(empty[1], empty[2]);
        Assert.NotSame(e0, e1); Assert.NotSame(e0, e2); Assert.NotSame(e1, e2);
        Assert.NotSame(nonempty[0], nonempty[1]); Assert.NotSame(n0, n1); Assert.NotSame(n0.Items, n1.Items);
        var d0 = Assert.IsType<PyDict>(empty[0][4]);
        var d1 = Assert.IsType<PyDict>(empty[1][4]);
        var d2 = Assert.IsType<PyDict>(empty[2][4]);
        Assert.NotSame(d0, d1); Assert.NotSame(d0, d2); Assert.NotSame(d1, d2);
        d1.Set("changed", marker);
        Assert.Equal(0, d0.Count); Assert.Equal(0, d2.Count);
        Assert.Same(marker, empty[0][0]); Assert.Same(other, empty[1][0]); Assert.Same(marker, empty[2][0]);
        output.WriteLine($"BINDER_EMPTY_BACKING_RECEIPT empty01={ReferenceEquals(e0.Items,e1.Items)} empty02={ReferenceEquals(e0.Items,e2.Items)} empty12={ReferenceEquals(e1.Items,e2.Items)} nonempty01={ReferenceEquals(n0.Items,n1.Items)} fresh_tuple_dict_bound=True");
        GC.KeepAlive(empty); GC.KeepAlive(nonempty);
    }
}

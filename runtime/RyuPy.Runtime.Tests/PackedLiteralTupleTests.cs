using System;
using System.Collections.Generic;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PackedLiteralTupleTests
{
    private static string Payload()
    {
        var c = new List<char> { (char)0x504c, (char)1, (char)64, (char)3, (char)2, (char)0, (char)2 };
        for (int child = 0; child < 2; child++)
        {
            c.Add((char)0);
            c.Add((char)32);
            for (int i = 0; i < 32; i++) c.Add((char)(1 + i % 2));
        }
        return new string(c.ToArray());
    }

    [Fact]
    public void MaterializationIsFreshButUsesTheExactCanonicalPool()
    {
        object a = PyOps.BoxInt(1000), b = PyOps.BoxInt(123456);
        object?[] pool = [a, b];
        PyTuple first = Assert.IsType<PyTuple>(PyOps.MakePackedLiteralTuple(pool, Payload()));
        PyTuple second = Assert.IsType<PyTuple>(PyOps.MakePackedLiteralTuple(pool, Payload()));
        Assert.NotSame(first, second);
        Assert.Equal(2, first.Length);
        var child0 = Assert.IsType<PyTuple>(first.Items[0]);
        var child1 = Assert.IsType<PyTuple>(first.Items[1]);
        Assert.NotSame(child0, child1);
        Assert.NotSame(child0, second.Items[0]);
        Assert.Equal(32, child0.Length);
        foreach (var child in new[] { child0, child1, Assert.IsType<PyTuple>(second.Items[0]) })
        {
            for (int i = 0; i < child.Length; i++) Assert.Same(pool[i % 2], child.Items[i]);
        }
        Assert.True(PyHash.Equal(first, second));
        Assert.Equal(PyHash.Of(first), PyHash.Of(second));
        Assert.Same(a, pool[0]);
        Assert.Same(b, pool[1]);
    }

    [Fact]
    public void InvalidPrivatePayloadNeverMutatesPoolOrPoisonsValidRetry()
    {
        object a = PyOps.BoxInt(1000), b = PyOps.BoxInt(123456);
        object?[] pool = [a, b];
        string valid = Payload();
        var malformed = new List<string> { "", valid[..^1], valid + "x" };
        foreach ((int position, char value) in new (int,char)[]
        {
            (0, (char)1), (1, (char)2), (2, (char)63), (3, (char)4), (4, (char)1),
            (4, (char)9), (5, (char)1), (6, (char)8193), (8, (char)0),
            (8, (char)8193), (9, (char)3), (10, (char)0)
        })
        {
            char[] bad = valid.ToCharArray();
            bad[position] = value;
            malformed.Add(new string(bad));
        }
        foreach (var bad in malformed)
        {
            Assert.Throws<InvalidOperationException>(() => PyOps.MakePackedLiteralTuple(pool, bad));
            Assert.Same(a, pool[0]); Assert.Same(b, pool[1]);
        }
        Assert.Throws<InvalidOperationException>(() => PyOps.MakePackedLiteralTuple([a, null], valid));
        Assert.Throws<InvalidOperationException>(() => PyOps.MakePackedLiteralTuple([a, "not an int"], valid));
        Assert.Throws<InvalidOperationException>(() => PyOps.MakePackedLiteralTuple([], valid));
        Assert.Throws<InvalidOperationException>(() => PyOps.MakePackedLiteralTuple(new object?[8193], valid));
        PyTuple retry = Assert.IsType<PyTuple>(PyOps.MakePackedLiteralTuple(pool, valid));
        Assert.Same(a, Assert.IsType<PyTuple>(retry.Items[0]).Items[0]);
    }
}

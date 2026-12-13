using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyAnyAllTests
{
    private sealed class Cursor(params object?[] values) : IPyIterator
    {
        internal int Calls;
        internal int Reads;
        public bool MoveNext()
        {
            Calls++;
            if (Calls > values.Length) throw new PyValueError("past end");
            return true;
        }
        public object? Current() { Reads++; return values[Calls - 1]; }
    }

    [Theory]
    [InlineData("all", true, false)]
    [InlineData("any", false, true)]
    public void ConsumesOnlyThroughFirstDecisiveItem(string function, bool neutral, bool decisive)
    {
        var iterator = new Cursor(neutral, decisive, 42L);
        Assert.Equal(decisive, PyOps.CallBuiltin(function, [iterator], [], []));
        Assert.Equal(2, iterator.Calls);
        Assert.Equal(2, iterator.Reads);
        Assert.True(iterator.MoveNext());
        Assert.Equal(42L, iterator.Current());
        var failed = new Cursor(neutral);
        var error = Assert.Throws<PyValueError>(() => PyOps.CallBuiltin(function, [failed], [], []));
        Assert.Equal("past end", error.PyMessage);
        Assert.Equal(2, failed.Calls);
        Assert.Equal(1, failed.Reads);
    }

    [Theory]
    [InlineData("any", false)]
    [InlineData("all", true)]
    public void EmptyInputsAndPrivateArrayCarrier(string function, bool neutral)
    {
        Assert.Equal(neutral, PyOps.CallBuiltin(function, [new PyTuple([])], [], []));
        Assert.Equal(neutral, PyOps.CallBuiltin(function, [Array.Empty<object?>()], [], []));
        Assert.Equal(!neutral, PyOps.CallBuiltin(function, [new object?[] { neutral, !neutral }], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallBuiltin(function, [42L], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallBuiltin(function, [], [], []));
    }
}

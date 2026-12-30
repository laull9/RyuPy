// Test-only observation of existing min/max explicit default handling, before any product guard.
using System.Collections.Generic;
using Xunit;
using Xunit.Abstractions;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class MinMaxDefaultArgumentBaselineTests
{
    private readonly ITestOutputHelper output;
    public MinMaxDefaultArgumentBaselineTests(ITestOutputHelper output) => this.output = output;

    [Fact]
    public void CurrentMultipleArgumentsIgnoreExplicitFallbackAndCallKey()
    {
        object three = 3L, one = 1L, sentinel = new object();
        var marker = new PyValueError("marker");
        foreach (string name in new[] { "min", "max" })
        {
            foreach (object fallback in new object[] { PyNone.Instance, 0L, sentinel })
            {
                var seen = new List<object?>();
                var key = PyNativeFunctions.Create("key", ["value"], [null], 1, args =>
                {
                    seen.Add(args[0]);
                    return args[0];
                });
                Assert.Same(name=="min" ? one : three,
                    PyOps.CallBuiltin(name, [three, one], ["default", "key"], [fallback, key]));
                Assert.Equal(new object?[] { three, one }, seen);
                seen.Clear();
                var bad = PyNativeFunctions.Create("bad", ["value"], [null], 1, args =>
                {
                    seen.Add(args[0]); throw marker;
                });
                Assert.Same(marker, Assert.Throws<PyValueError>(() =>
                    PyOps.CallBuiltin(name, [three, one], ["default", "key"], [fallback, bad])));
                Assert.Equal(new object?[] { three }, seen);
                seen.Clear();
                Assert.Same(fallback,
                    PyOps.CallBuiltin(name, [new PyList()], ["default", "key"], [fallback, bad]));
                Assert.Empty(seen);
                Assert.Same(name=="min" ? one : three,
                    PyOps.CallBuiltin(name, [three, one], ["key"], [key]));
                Assert.Equal(new object?[] { three, one }, seen);
                output.WriteLine($"MINMAX_DEFAULT_OLD {name} explicit={(ReferenceEquals(fallback,sentinel) ? "sentinel" : ReferenceEquals(fallback,PyNone.Instance) ? "none" : "zero")} ignored=True key_called=True marker_identity=True empty_and_no_default=True");
            }
        }
    }
}

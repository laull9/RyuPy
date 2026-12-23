// 编译的静态 exec 冷路径：原字典与真实内建身份、失败前写入和 <string> 栈来源。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyStaticExecTests
{
    private static object? Op(string name, params object?[] args) =>
        PyOps.CallBuiltin("@exec-" + name, args, [], []);

    [Fact]
    public void SeparateDictionariesRetainIdentityAndCaptureBuiltinsOnce()
    {
        var g = new PyDict(); var l = new PyDict(); var b = new PyDict();
        object mark = new PyList([]);
        g.Set("__builtins__", b); b.Set("shared", 2L); g.Set("shared", 3L); l.Set("shared", mark);
        var frame = Op("begin", PyOps.BuiltinFunction("exec"), "dst = shared", g, l);
        g.Set("__builtins__", new PyDict());
        b.Set("late", 8L);
        Op("copy", frame, "dst", "shared", 1L);
        Op("copy", frame, "dst2", "late", 2L);
        Assert.True(l.TryGet("dst", out var result)); Assert.Same(mark, result);
        Assert.True(l.TryGet("dst2", out var second)); Assert.Equal(8L, second);
        Assert.False(g.TryGet("dst", out _)); Assert.Same(PyNone.Instance, Op("end", frame));
    }

    [Fact]
    public void MissingNameLeavesEarlierWritesAndExactFrameButNoLeakedDepth()
    {
        var d = new PyDict(); var before = PyTraceback.CaptureDepth();
        var frame = Op("begin", PyOps.BuiltinFunction("exec"), "x=1\ny=absent", d);
        Op("store", frame, "x", 1L, 1L);
        var ex = Assert.Throws<PyNameError>(() => Op("copy", frame, "y", "absent", 2L));
        Assert.Equal("name 'absent' is not defined", ex.PyMessage);
        Assert.Equal("absent", PyObject.GetAttr(ex, "name"));
        Assert.Contains(ex.Frames, f => f.File == "<string>" && f.Line == 2 && f.Function == "<module>");
        Assert.Equal(before, PyTraceback.CaptureDepth()); Assert.True(d.TryGet("x", out _));
        Assert.False(d.TryGet("y", out _)); Assert.True(d.TryGet("__builtins__", out _));
    }

    [Fact]
    public void UncompiledDynamicTextCannotEnterAnyExecutionEngine()
    {
        var d = new PyDict();
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallBuiltin("exec", ["x = 1", d], [], []));
        Assert.Equal(0, d.Count);
    }
}

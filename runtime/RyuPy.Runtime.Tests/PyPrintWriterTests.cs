// 直接验证输出目标绑定/逐段副作用与 None 的失败边界；原生应用及 Python 子类由双 oracle 另验。
using System;
using System.Collections.Generic;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyPrintWriterTests
{
    private sealed class Piece(Func<string> convert) : PyNativeObject
    {
        public override string TypeName => "piece";
        public override object? GetAttr(string name) => throw Missing(name);
        public override string PythonStr() => convert();
    }

    private sealed class Target(List<string> log) : PyNativeObject
    {
        public override string TypeName => "target";
        public int Generation;
        public PyValueError? MissingWrite;
        public override object? GetAttr(string name)
        {
            if (name == "flush") return PyNativeFunctions.Create(name, [], [], 0, _ =>
            {
                log.Add("flush"); return PyNone.Instance;
            });
            if (name != "write") throw Missing(name);
            int before = Generation;
            log.Add("get:" + before);
            if (MissingWrite is { } error) throw error;
            return PyNativeFunctions.Create(name, ["s"], [null], 1, a =>
            {
                log.Add(before + ":" + Generation + ":" + a[0]); return PyNone.Instance;
            });
        }
    }

    [Fact]
    public void PiecesFetchTheCurrentWriterBeforeUserConversionNotAfterIt()
    {
        var log = new List<string>();
        var target = new Target(log);
        var value = new Piece(() => { log.Add("convert"); target.Generation++; return "x"; });
        PyOps.CallBuiltin("print", [value, value], ["file", "sep", "end", "flush"], [target, "|", "!", true]);
        Assert.Equal(["get:0", "convert", "0:1:x", "get:1", "1:1:|", "get:1", "convert",
            "1:2:x", "get:2", "2:2:!", "flush"], log);
    }

    [Fact]
    public void LookupFailureOwnsTheExceptionAndBadOptionsDoNotResolveWrite()
    {
        var log = new List<string>();
        var error = new PyValueError("write lookup failed");
        var target = new Target(log) { MissingWrite = error };
        var value = new Piece(() => throw new InvalidOperationException("converted too early"));
        Assert.Same(error, Assert.Throws<PyValueError>(() => Builtins.WriteObject(target, value)));
        Assert.Equal(["get:0"], log);
        Assert.Equal("sep must be None or a string, not int", Assert.Throws<PyTypeError>(() =>
            PyOps.CallBuiltin("print", [value], ["file", "sep", "end"], [target, 2L, 3L])).Message);
        Builtins.WriteObject(PyNone.Instance, value);
        Assert.Equal(["get:0"], log);
    }
}

using System;
using System.Collections.Generic;
using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyJsonDecoderTests
{
    private static object Decoder(string[]? names = null, object?[]? values = null) =>
        PyOps.CallValue(PyJsonModule.CreateAttributes()["JSONDecoder"], [], names ?? [], values ?? [])!;
    private static object? Call(object obj, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(obj, name), args, [], []);

    [Fact]
    public void ActualTypeAndIndependentTextFraming()
    {
        object decoder = Decoder();
        var type = Assert.IsType<PyNativeType>(PyObject.TypeOf(decoder));
        Assert.Same(PyJsonModule.CreateAttributes()["JSONDecoder"], type);
        Assert.Same(type, PyObject.GetAttr(decoder, "__class__"));
        Assert.Equal("json.decoder", type.Module);
        Assert.Equal("JSONDecoder", type.Name);
        Assert.True(type.Accepts(decoder));
        Assert.Equal("('😀', 3)", PyRepr.Repr(Call(decoder, "raw_decode", "\"😀\" 42")));
        Assert.Equal("(42, 6)", PyRepr.Repr(Call(decoder, "raw_decode", "\"😀\" 42", 4L)));
        Assert.Equal("([1], 6)", PyRepr.Repr(Call(decoder, "raw_decode", "😀: [1]", 3L)));
        Assert.Equal("('😀', 14)", PyRepr.Repr(Call(decoder, "raw_decode", "\"\\ud83d\\ude00\" {}")));
        object? raw = PyObject.GetAttr(decoder, "raw_decode");
        Assert.Equal("([1, 2], 5)", PyRepr.Repr(PyOps.CallValue(raw, ["[1,2]{}"], [], [])));
        Assert.Equal("({}, 7)", PyRepr.Repr(PyOps.CallValue(raw, ["[1,2]{}", 5L], [], [])));
        Assert.Equal("(0, 1)", PyRepr.Repr(Call(decoder, "raw_decode", "012")));
    }

    [Fact]
    public void RawAndFullErrorsHaveActualCodepointPositions()
    {
        object decoder = Decoder();
        Assert.Equal("[1, 2]", PyRepr.Repr(Call(decoder, "decode", " \t[1,2]\r\n")));
        var error = Assert.Throws<PyJSONDecodeError>(() => Call(decoder, "raw_decode", "  [1] tail"));
        Assert.Equal(0L, error.Pos);
        error = Assert.Throws<PyJSONDecodeError>(() => Call(decoder, "decode", "\"😀\" 42"));
        Assert.Equal("Extra data", error.Msg);
        Assert.Equal(4L, error.Pos);
        Assert.Equal("Expecting value", Assert.Throws<PyJSONDecodeError>(() => Call(decoder, "decode", "\ufeff42")).Msg);
        Assert.Equal("Unexpected UTF-8 BOM (decode using utf-8-sig)", Assert.Throws<PyJSONDecodeError>(() =>
            PyOps.CallValue(PyJsonModule.CreateAttributes()["loads"], ["\ufeff42"], [], [])).Msg);
        error = Assert.Throws<PyJSONDecodeError>(() => Call(decoder, "raw_decode", "😀\n", 9L));
        Assert.Equal((9L, 2L, 8L), (error.Pos, error.LineNo, error.ColNo));
        Assert.Equal("Expecting value: line 2 column 8 (char 9)", error.Message);
        Assert.Equal("idx cannot be negative", Assert.Throws<PyValueError>(() => Call(decoder, "raw_decode", "42", -1L)).Message);
        Assert.Equal("Python int too large to convert to C ssize_t", Assert.Throws<PyOverflowError>(() =>
            Call(decoder, "raw_decode", "42", BigInteger.One << 100)).Message);
        Assert.Throws<PyNotImplementedError>(() => Call(decoder, "raw_decode", "", long.MaxValue));
        Assert.Equal("(42, 3)", PyRepr.Repr(Call(decoder, "raw_decode", " 42", true)));
        Assert.Equal("'float' object cannot be interpreted as an integer", Assert.Throws<PyTypeError>(() =>
            Call(decoder, "raw_decode", "42", 0.0)).Message);
    }

    [Fact]
    public void HooksPreserveTokensPairsPrecedenceAndFailureIdentity()
    {
        var events = new List<string>();
        var echo = PyNativeFunctions.Create("echo", ["value"], [null], 1, a =>
        {
            events.Add((string)a[0]!); return a[0];
        });
        var pairs = PyNativeFunctions.Create("pairs", ["value"], [null], 1, a => a[0]);
        var unused = PyNativeFunctions.Create("unused", ["value"], [null], 1, _ =>
            throw new PyValueError("object hook must not run"));
        object decoder = Decoder(["parse_int", "parse_float", "parse_constant", "object_pairs_hook", "object_hook"],
            [echo, echo, echo, pairs, unused]);
        Assert.Equal("([('x', '1'), ('x', '2'), ('y', '1.25'), ('z', 'NaN')], 30)",
            PyRepr.Repr(Call(decoder, "raw_decode", "{\"x\":1,\"x\":2,\"y\":1.25,\"z\":NaN} tail")));
        Assert.Equal(new[] { "1", "2", "1.25", "NaN" }, events);
        var sentinel = new PyValueError("sentinel");
        object bad = Decoder(["parse_int"], [PyNativeFunctions.Create("bad", ["value"], [null], 1, _ => throw sentinel)]);
        Assert.Same(sentinel, Assert.Throws<PyValueError>(() => Call(bad, "raw_decode", "42")));
        object defaults = Decoder(["parse_int", "parse_float", "parse_constant", "strict"], [0L, false, "", false]);
        Assert.Equal("[2, 2.5, nan, 'a\\tb']", PyRepr.Repr(Call(defaults, "decode", "[2,2.5,NaN,\"a\tb\"]")));
    }

    [Fact]
    public void ReentrantDecoderDoesNotShareParserOffset()
    {
        object? decoder = null;
        var events = new List<string>();
        var hook = PyNativeFunctions.Create("hook", ["value"], [null], 1, a =>
        {
            string token = (string)a[0]!;
            events.Add(token);
            if (token == "1")
                Assert.Equal("({'inner': 2}, 11)", PyRepr.Repr(Call(decoder!, "raw_decode", "{\"inner\":2} more")));
            return long.Parse(token, System.Globalization.CultureInfo.InvariantCulture);
        });
        decoder = Decoder(["parse_int"], [hook]);
        Assert.Equal("([1, 3], 5)", PyRepr.Repr(Call(decoder, "raw_decode", "[1,3] tail")));
        Assert.Equal(new[] { "1", "2", "3" }, events);
        Assert.Equal(4L, Call(decoder, "decode", "4"));
    }
}

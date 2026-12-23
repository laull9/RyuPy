using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

public class PyStandardStreamWriterTests
{
    private static object? Call(PyStandardStream stream, string method, params object?[] args) =>
        PyOps.CallMethod(stream, method, args, [], []);

    [Fact]
    public void WriteUsesRealTextAndPythonCodePointCount()
    {
        var writer = new StringWriter();
        var stream = new PyStandardStream("<stdout>", null, writer);
        var value = new PyStringInstance(new PyClass("Text"), "尾😀");
        var saved = stream.GetAttr("write");
        Assert.Equal(2L, PyOps.CallValue(saved, [value], [], []));
        Assert.Equal(0L, Call(stream, "write", ""));
        Assert.Equal("尾😀", writer.ToString());
        Assert.Equal("write() argument must be str, not bytes",
            Assert.Throws<PyTypeError>(() => Call(stream, "write", new PyBytes([]))).PyMessage);
        Assert.Equal("write() argument must be str, not None",
            Assert.Throws<PyTypeError>(() => Call(stream, "write", PyNone.Instance)).PyMessage);
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(saved, [], ["text"], ["x"]));
        Assert.Throws<PyTypeError>(() => Call(stream, "writelines", "x", "x"));
        Assert.Throws<PyTypeError>(() => PyOps.CallMethod(stream, "writelines", [], ["lines"], ["x"]));
        Assert.Equal("尾😀", writer.ToString());
    }

    [Fact]
    public void PartialFailureDoesNotConsumeLaterItemsOrUndoOutput()
    {
        var writer = new StringWriter();
        var stream = new PyStandardStream("<stderr>", null, writer);
        var lines = new Source([new PyStringInstance(new PyClass("Text"), "ok"), 1L, "after"]);
        var saved = stream.GetAttr("writelines");
        Assert.Equal("write() argument must be str, not int",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(saved, [lines], [], [])).PyMessage);
        Assert.Equal(2, lines.Moves);
        Assert.Equal("ok", writer.ToString());
        Assert.Same(PyNone.Instance, PyOps.CallValue(saved, [new PyTuple(["x", "尾"])], [], []));
        Assert.Equal("okx尾", writer.ToString());
        var failure = new PyValueError("iterator failure");
        Assert.Same(failure, Assert.Throws<PyValueError>(() =>
            Call(stream, "writelines", new Source(["!"], failure))));
        Assert.Equal("okx尾!", writer.ToString());
    }

    [Fact]
    public void ClosedAndReadOnlyChecksRespectIterationOrder()
    {
        var input = new PyStandardStream("<stdin>", new StringReader(""), null);
        Assert.Same(PyNone.Instance, Call(input, "writelines", new PyTuple([])));
        var lines = new Source(["x", "y"]);
        Assert.Throws<PyUnsupportedOperation>(() => Call(input, "writelines", lines));
        Assert.Equal(1, lines.Moves);
        Call(input, "close");
        Assert.Throws<PyValueError>(() => Call(input, "writelines", lines));
        Assert.Equal(1, lines.Moves);
        Assert.Throws<PyTypeError>(() => Call(input, "write", 1L));
        Assert.Throws<PyValueError>(() => Call(input, "write", "x"));
    }

    [Fact]
    public void ExplicitSurrogatesNeverMergeOrLeakReplacementBytes()
    {
        var writer = new StringWriter();
        var stream = new PyStandardStream("<stdout>", null, writer);
        Assert.Equal("strict", stream.GetAttr("errors"));
        string split = PyUnicodePoints.FromPoints("\u0001\uf600\0\ud83d\0\ude00");
        var item = new PyStringInstance(new PyClass("Text"), split);
        Assert.Equal(3L, PyText.Length(split));
        Assert.Equal(2L, Call(stream, "write", "😀😀"));
        var error = Assert.ThrowsAny<PyUnicodeEncodeError>(() =>
            Call(stream, "writelines", new PyTuple(["before", item, "after"])));
        Assert.Equal("'utf-8' codec can't encode characters in position 1-2: surrogates not allowed", error.PyMessage);
        Assert.Same(item, error.Args[1]);
        Assert.Equal(1L, error.Args[2]);
        Assert.Equal(3L, error.Args[3]);
        error = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Call(stream, "write", "😀\udc80"));
        Assert.Equal("'utf-8' codec can't encode character '\\udc80' in position 1: surrogates not allowed", error.PyMessage);
        Assert.Equal("😀😀before", writer.ToString());
    }

    private sealed class Source(object?[] items, PyBaseException? failure = null) : IPyIterator
    {
        public int Moves { get; private set; }
        public bool MoveNext()
        {
            if (++Moves <= items.Length) return true;
            if (failure != null) throw failure;
            return false;
        }
        public object? Current() => items[Moves - 1];
    }
}

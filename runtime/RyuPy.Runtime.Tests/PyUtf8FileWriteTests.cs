using System.Text;
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

public class PyUtf8FileWriteTests
{
    private static object Open(bool gzip, string path, string mode, string? newline = null,
        string? encoding = "utf-8", string? errors = "strict") => gzip
        ? PyGzipFile.Open([path, mode, 9L, encoding, errors, newline])!
        : PyIO.Open([path, mode], ["encoding", "errors", "newline"], [encoding, errors, newline])!;

    private static object? Call(object stream, string method, params object?[] args) =>
        PyOps.CallMethod(stream, method, args, [], []);

    [Theory]
    [InlineData(false, null)]
    [InlineData(true, null)]
    [InlineData(false, "")]
    [InlineData(true, "")]
    [InlineData(false, "\n")]
    [InlineData(true, "\n")]
    [InlineData(false, "\r")]
    [InlineData(true, "\r")]
    [InlineData(false, "\r\n")]
    [InlineData(true, "\r\n")]
    public void LogicalRangeAndSourceFollowTranslation(bool gzip, string? newline)
    {
        string path = Path.GetTempFileName();
        string eol = newline is null ? Environment.NewLine : newline == "" ? "\n" : newline;
        try
        {
            var f = Open(gzip, path, "wt", newline);
            try
            {
                var write = PyObject.GetAttr(f, "write");
                Assert.Equal(3L, PyOps.CallValue(write, ["A😀\n"], [], []));
                string pair = Builtins.StrConcat("\ud83d", "\ude00");
                string input = Builtins.StrConcat3("😀\n", pair, Builtins.StrConcat("X\n", pair));
                var bad = Assert.ThrowsAny<PyUnicodeEncodeError>(() => PyOps.CallValue(write, [input], [], []));
                Assert.Equal(5, bad.Args.Length);
                Assert.Equal("utf-8", bad.Args[0]);
                var observed = Assert.IsType<string>(bad.Args[1]);
                Assert.Equal(eol == "\n", ReferenceEquals(observed, input));
                Assert.True(PyHash.Equal(observed, Builtins.StrConcat3("😀" + eol, pair, Builtins.StrConcat("X" + eol, pair))));
                long index = 1 + eol.Length;
                Assert.Equal(index, bad.Args[2]);
                Assert.Equal(index + 2, bad.Args[3]);
                Assert.Equal("surrogates not allowed", bad.Args[4]);
                Assert.Equal($"'utf-8' codec can't encode characters in position {index}-{index + 1}: surrogates not allowed", bad.PyMessage);
                var lone = Assert.ThrowsAny<PyUnicodeEncodeError>(() =>
                    Call(f, "writelines", new PyTuple(["kept", "😀\ud800😀", "lost"])));
                Assert.Equal("'utf-8' codec can't encode character '\\ud800' in position 1: surrogates not allowed", lone.PyMessage);
                Assert.Equal(1L, Call(f, "write", "!"));
            }
            finally { Call(f, "close"); }
            var reader = Open(gzip, path, "rb", null, null, null);
            try
            {
                var data = Assert.IsType<PyBytes>(Call(reader, "read"));
                Assert.Equal(Encoding.UTF8.GetBytes("A😀" + eol + "kept!"), data.Bytes);
            }
            finally { Call(reader, "close"); }
        }
        finally { File.Delete(path); }
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void NoChangeToOtherEncodingsModesOrSubclassAdmission(bool gzip)
    {
        string path = Path.GetTempFileName();
        try
        {
            foreach (var policy in new[] { "surrogatepass", "surrogateescape", "replace", "ignore" })
                Assert.Throws<PyNotImplementedError>(() => Open(gzip, path, "wt", errors: policy));
            foreach (var codec in new[] { "utf-8", "ascii", "latin-1" })
            {
                var f = Open(gzip, path, "wt", encoding: codec);
                try
                {
                    Assert.Throws<PyTypeError>(() => Call(f, "write", new PyStringInstance(new PyClass("S"), "ok")));
                    if (codec != "utf-8")
                    {
                        var bad = Assert.ThrowsAny<PyUnicodeEncodeError>(() => Call(f, "write", "😀"));
                        Assert.Equal("encoding failed in strict mode", bad.PyMessage);
                    }
                }
                finally { Call(f, "close"); }
            }
        }
        finally { File.Delete(path); }
    }
}

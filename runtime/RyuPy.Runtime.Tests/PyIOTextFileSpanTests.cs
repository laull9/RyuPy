// 纯Python工厂的严格字符解码与公开构造器旧string路径；真实普通临时文件/字节游标。
using System;
using System.IO;
using System.Linq;
using System.Text;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyIOTextFileSpanTests
{
    private static object? Call(PyIOStream stream, string name, params object?[] args) =>
        PyOps.CallValue(stream.GetAttr(name), args, [], []);

    private static PyIOStream Optimized(string path, string encoding, string? newline) =>
        (PyIOStream)PyIO.Open([path, "r"], ["encoding", "newline"], [encoding, newline])!;

    private static PyIOTextFile Legacy(string path, string encoding, string? newline, Encoding? codec = null) =>
        new(File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite),
            codec ?? PyIO.Codec(encoding), encoding, newline, true, false, path, "r", false);

    private static void WithFile(byte[] bytes, Action<string> body)
    {
        string directory = Path.Combine(Path.GetTempPath(), "ryupy-span-read-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        try
        {
            string path = Path.Combine(directory, "data");
            File.WriteAllBytes(path, bytes);
            body(path);
        }
        finally { Directory.Delete(directory, true); }
    }

    [Fact]
    public void EveryNewlineModeAndReadBoundaryMatchesLegacyScalarAndByteCookie()
    {
        var utf8 = new UTF8Encoding(false, true);
        foreach (var (encoding, bytes) in new[]
        {
            ("utf-8", utf8.GetBytes("\uFEFFA\r\n猫\r🎉\n\0e\u0301\r\n\U0010FFFFZ\r")),
            ("ascii", Encoding.ASCII.GetBytes("A\r\nB\rC\n\0D\r")),
            ("latin-1", new byte[] { 65, 13, 10, 255, 13, 128, 10, 0, 90, 13 }),
        })
        foreach (string? newline in new string?[] { null, "", "\n", "\r", "\r\n" })
        {
            WithFile(bytes, path =>
            {
                var fast = Optimized(path, encoding, newline);
                var legacy = Legacy(path, encoding, newline);
                try
                {
                    void Compare(string method, params object?[] args)
                    {
                        Assert.Equal(Call(legacy, method, args), Call(fast, method, args));
                        Assert.Equal(Call(legacy, "tell"), Call(fast, "tell"));
                    }
                    Compare("read", 0L); Compare("read", 1L);
                    var cookie = Call(fast, "tell");
                    Compare("read", 2L); Compare("seek", cookie); Compare("read", 2L);
                    Compare("seek", 0L);
                    foreach (long size in new long[] { 0, 1, 2, 3, 5, -1 }) Compare("readline", size);
                    Compare("read", long.MaxValue); Compare("read", -1L);
                    Compare("seek", 0L);
                    while (true)
                    {
                        bool left = legacy.MoveNext(), right = fast.MoveNext();
                        Assert.Equal(left, right);
                        Assert.Equal(Call(legacy, "tell"), Call(fast, "tell"));
                        if (!left) break;
                        Assert.Equal(legacy.Current(), fast.Current());
                    }
                    Compare("seek", 0L);
                    Assert.Equal(Assert.IsType<PyList>(Call(legacy, "readlines", 3L)).Items.ToArray(),
                        Assert.IsType<PyList>(Call(fast, "readlines", 3L)).Items.ToArray());
                    Compare("read", -1L);
                }
                finally { fast.Close(); legacy.Close(); }
            });
        }
    }

    [Fact]
    public void UniversalCrLfAndAstralCodePointsKeepRealByteCursor()
    {
        WithFile(Encoding.UTF8.GetBytes("A\r\n猫\r🎉\nZ"), path =>
        {
            var stream = Optimized(path, "utf-8", null);
            try
            {
                Assert.Equal("A\n", Call(stream, "read", 2L));
                Assert.Equal(3L, Call(stream, "tell"));
                Assert.Equal("猫", Call(stream, "read", 1L));
                Assert.Equal(6L, Call(stream, "tell"));
                // 非LF前瞻必须恢复到真实UTF8码点起点，不读取下一个可见字符。
                Assert.Equal("\n", Call(stream, "read", 1L));
                var cookie = Call(stream, "tell");
                Assert.Equal(7L, cookie);
                Assert.Equal("🎉", Call(stream, "read", 1L));
                Assert.Equal(11L, Call(stream, "tell"));
                Call(stream, "seek", cookie);
                Assert.Equal("🎉", Call(stream, "read", 1L));
                Assert.Equal("\nZ", Call(stream, "read", -1L));
                Assert.Equal(13L, Call(stream, "tell"));
                Assert.Equal("", Call(stream, "read", 1L));
                Assert.Equal(13L, Call(stream, "tell"));
            }
            finally { stream.Close(); }
        });
    }

    [Fact]
    public void StrictMalformedBytesAndCrLookaheadKeepOldFailurePositionContextAndFrames()
    {
        foreach (var (encoding, bytes, prefix, consumed) in new[]
        {
            ("utf-8", new byte[] { 65, 0x80, 90 }, 1, 2),
            ("utf-8", new byte[] { 65, 0xe2, 0x28, 0xa1, 90 }, 1, 4),
            ("utf-8", new byte[] { 65, 0xf4, 0x90, 0x80, 0x80, 90 }, 1, 5),
            ("utf-8", new byte[] { 65, 0xc2 }, 1, 2),
            ("utf-8", new byte[] { 13, 0xed, 0xa0, 0x80, 90 }, 0, 4),
            ("ascii", new byte[] { 65, 0xff, 90 }, 1, 2),
        })
        WithFile(bytes, path =>
        {
            var fast = Optimized(path, encoding, null);
            var legacy = Legacy(path, encoding, null);
            var outer = new PyValueError("outer");
            object? previous = PyErrors.EnterHandler(outer);
            long depth = PyTraceback.PushFrame("textio.py", "read");
            try
            {
                PyTraceback.SetLine(42);
                foreach (var stream in new[] { fast, legacy })
                {
                    Assert.Equal("", Call(stream, "read", 0L));
                    Assert.Equal(0L, Call(stream, "tell"));
                    if (prefix != 0)
                    {
                        Assert.Equal("A", Call(stream, "read", 1L));
                        Assert.Equal(1L, Call(stream, "tell"));
                    }
                }
                var first = Assert.Throws<PyUnicodeDecodeError>(() => Call(fast, "read"));
                var old = Assert.Throws<PyUnicodeDecodeError>(() => Call(legacy, "read"));
                Assert.Equal(old.Message, first.Message);
                Assert.Equal("decoding failed in strict mode", first.Message);
                Assert.Same(outer, first.Context); Assert.Same(outer, old.Context);
                Assert.Equal(old.Frames.ToArray(), first.Frames.ToArray());
                Assert.Contains(new PyStackFrame("textio.py", "read", 42), first.Frames);
                Assert.Equal((long)consumed, Call(fast, "tell"));
                Assert.Equal((long)consumed, Call(legacy, "tell"));
                // 无预读：错误后保留的下一字节或EOF须真实相同。
                Assert.Equal(Call(legacy, "read", 1L), Call(fast, "read", 1L));
                Call(fast, "seek", 0L);
                var retry = Assert.Throws<PyUnicodeDecodeError>(() => Call(fast, "read"));
                Assert.NotSame(first, retry);
                Assert.Equal(first.Message, retry.Message);
                Assert.Same(outer, retry.Context); Assert.Same(outer, PyErrors.Current);
            }
            finally
            {
                PyTraceback.PopTo(depth); PyErrors.LeaveHandler(previous);
                fast.Close(); legacy.Close();
            }
        });
    }

    [Fact]
    public void PublicConstructorDoesNotNarrowAnUnprovenDecoderFallback()
    {
        WithFile([255, 65], path =>
        {
            var replacement = Encoding.GetEncoding(20127, EncoderFallback.ExceptionFallback,
                new DecoderReplacementFallback("XYZ"));
            var stream = Legacy(path, "ascii", "\n", replacement);
            try
            {
                // 非Python工厂的旧公开codec可能产生超过两个UTF16单元；保留原string行为。
                Assert.Equal("XYZ", Call(stream, "read", 1L));
                Assert.Equal(1L, Call(stream, "tell"));
                Assert.Equal("A", Call(stream, "read", 1L));
            }
            finally { stream.Close(); }
        });
    }
}

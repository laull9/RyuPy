// 明确检查宿主转换边界；模拟各 ABI 的数值表不替代该平台的 CPython 进程差分。
using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyStatTests
{
    private static object? Call(Dictionary<string, object?> attrs, string name, object? value) =>
        PyOps.CallValue(attrs[name], [value], [], []);

    [Theory]
    [InlineData("win-x64", 65535L, 0L)]
    [InlineData("osx-arm64", 65535L, 57344L)]
    [InlineData("linux-x64", 4294967295L, 0L)]
    public void ModeWidthAndKindUseTheTargetAbi(string rid, long max, long whiteout)
    {
        var attrs = PyStat.Create(rid);
        Assert.Equal(0x1000L, attrs["S_IFIFO"]);
        Assert.DoesNotContain("S_IFFIFO", attrs.Keys);
        Assert.Equal(true, Call(attrs, "S_ISFIFO", 0x1000L));
        Assert.Equal(whiteout, attrs["S_IFWHT"]);
        Assert.Equal(whiteout != 0, Call(attrs, "S_ISWHT", 0xE000L));
        Assert.Equal(false, Call(attrs, "S_ISWHT", 0L));
        Assert.Equal(whiteout != 0 ? "w---------" : "?---------", Call(attrs, "filemode", 0xE000L));
        Assert.Equal("?rwsrwsrwt", Call(attrs, "filemode", max));
        Assert.Equal(0xF000L, Call(attrs, "S_IFMT", max));
        Assert.Equal(0xFFFL, Call(attrs, "S_IMODE", max));
        Assert.Equal(1L, Call(attrs, "S_IMODE", true));
        foreach (var fn in new[] { "filemode", "S_IFMT", "S_IMODE", "S_ISREG", "S_ISDIR", "S_ISPORT" })
        {
            string Error(object input) =>
                Assert.Throws<PyOverflowError>(() => Call(attrs, fn, input)).PyMessage;
            Assert.Equal("mode out of range", Error(max + 1));
            Assert.Equal("can't convert negative value to unsigned int", Error(-1L));
            Assert.Equal("Python int too large to convert to C unsigned long", Error(BigInteger.One << 64));
            Assert.Equal("an integer is required", Assert.Throws<PyTypeError>(() => Call(attrs, fn, 42.0)).PyMessage);
        }
        Assert.Equal(0x20000L, attrs["FILE_ATTRIBUTE_NO_SCRUB_DATA"]);
        if (rid == "win-x64")
        {
            Assert.Equal(0xA000000CL, attrs["IO_REPARSE_TAG_SYMLINK"]);
            Assert.Equal(0xA0000003L, attrs["IO_REPARSE_TAG_MOUNT_POINT"]);
            Assert.Equal(0x8000001BL, attrs["IO_REPARSE_TAG_APPEXECLINK"]);
            Assert.Equal("Python int too large to convert to C unsigned long",
                Assert.Throws<PyOverflowError>(() => Call(attrs, "S_ISREG", 1L << 32)).PyMessage);
        }
        else Assert.DoesNotContain("IO_REPARSE_TAG_SYMLINK", attrs.Keys);
    }

    [Fact]
    public void KindIsAnExactMaskedValueNotAnIncludedBit()
    {
        Assert.Throws<PlatformNotSupportedException>(() => PyStat.Create("unknown"));
        var attrs = PyStat.Create("linux-x64");
        foreach (long mode in new[] { 0xC000L, 0xA000L, 0x7000L, 0xF000L })
        {
            Assert.Equal(false, Call(attrs, "S_ISREG", mode));
            Assert.Equal(false, Call(attrs, "S_ISDIR", mode));
        }
        Assert.Equal(true, Call(attrs, "S_ISSOCK", 0xC000L));
        Assert.Equal(true, Call(attrs, "S_ISLNK", 0xA000L));
        Assert.Equal("drwSr-Sr-T", Call(attrs, "filemode", 0x4FA4L));
        Assert.Equal("-rwsr-sr-t", Call(attrs, "filemode", 0x8FEDL));
        attrs["S_IFREG"] = 0L;
        Assert.Equal(true, Call(attrs, "S_ISREG", 0x8000L));
        Assert.Equal(false, Call(attrs, "S_ISREG", 0L));
    }
}

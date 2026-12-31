using System;
using System.Security.Cryptography;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyUnicodeCategoryTests
{
    private static object? Call(params object?[] args) =>
        PyOps.CallValue(PyUnicodeData.CreateAttributes()["category"], args, [], []);

    [Fact]
    public void AllCodepointsMatchIndependentPython31213Digest()
    {
        using var digest = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        Span<byte> pair = stackalloc byte[2];
        for (int point = 0; point <= 0x10ffff; point++)
        {
            string text = point <= 0xffff ? new string((char)point, 1) : char.ConvertFromUtf32(point);
            string result = Assert.IsType<string>(Call(text));
            Assert.Equal(2, result.Length);
            Assert.InRange((int)result[0], 0, 127);
            Assert.InRange((int)result[1], 0, 127);
            pair[0] = (byte)result[0];
            pair[1] = (byte)result[1];
            digest.AppendData(pair);
        }
        Assert.Equal("8085160539536024cb99f586e60b6ea9ee9db67d8c95201969ac34657016c1af",
            Convert.ToHexString(digest.GetHashAndReset()).ToLowerInvariant());
    }

    [Fact]
    public void FixedVersionAndCodepointDomain()
    {
        Assert.Equal("15.0.0", PyUnicodeData.CreateAttributes()["unidata_version"]);
        Assert.Equal("Cn", Call("\u0378"));
        Assert.Equal("Cn", Call("\ufdd0"));
        Assert.Equal("Cn", Call(char.ConvertFromUtf32(0x10ffff)));
        Assert.Equal("Cs", Call("\ud800"));
        Assert.Equal("Cs", Call("\udfff"));
        Assert.Equal("Co", Call("\ue000"));
        Assert.Equal("Co", Call(char.ConvertFromUtf32(0x100000)));
        Assert.Equal("So", Call(char.ConvertFromUtf32(0x1fae0)));
        Assert.Equal("Lo", Call(char.ConvertFromUtf32(0x11f02)));
        Assert.Equal("Lo", Call(char.ConvertFromUtf32(0x1e4d0)));
        // Existing UTF16 representation recognizes a valid surrogate pair as one
        // character. Do not claim it can distinguish two separately provided surrogates.
        Assert.Equal("So", Call(char.ConvertFromUtf32(0x1f600)));
        Assert.Equal("A", PyOps.CallValue(PyUnicodeData.CreateAttributes()["east_asian_width"], ["\u0301"], [], []));
        Assert.Equal(230L, PyOps.CallValue(PyUnicodeData.CreateAttributes()["combining"], ["\u0301"], [], []));
    }

    [Fact]
    public void CharacterAndArityGuardsUseExistingNativeContract()
    {
        foreach (object? value in new object?[] { "", "ab", "e\u0301", 1L, PyNone.Instance, new PyBytes([97]) })
            Assert.Throws<PyTypeError>(() => Call(value));
        Assert.Throws<PyTypeError>(() => Call());
        Assert.Throws<PyTypeError>(() => Call("a", "b"));
        Assert.Throws<PyTypeError>(() =>
            PyOps.CallValue(PyUnicodeData.CreateAttributes()["category"], [], ["chr"], ["a"]));
    }
}

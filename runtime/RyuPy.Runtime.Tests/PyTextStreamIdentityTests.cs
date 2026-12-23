// 实例类型不能由同名 Python 类、宿主代理、路径后缀或模块重绑伪造。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyTextStreamIdentityTests
{
    private sealed class Proxy : PyNativeObject
    {
        public override string TypeName => "TextIOWrapper";
        public override object? GetAttr(string name) => throw Missing(name);
    }

    [Fact]
    public void StandardStreamAndShadowKeepSeparateIdentities()
    {
        var root = PyTextStreamIdentity.Type;
        var stream = new PyStandardStream("capture", null, new StringWriter());
        Assert.Same(root, PyObject.TypeOf(stream));
        Assert.Same(root, PyObject.GetAttr(stream, "__class__"));
        Assert.True(root.Accepts(stream));
        foreach (object? other in new object?[] { new Proxy(), new PyInstance(new PyClass(root.Name)),
            new StringWriter(), PyIO.CreateBytesIO([], [], []), PyIO.CreateStringIO([], [], []) })
        {
            Assert.False(root.Accepts(other));
            Assert.NotSame(root, PyObject.TypeOf(other));
        }
#if NATIVE_UTF8_BUFFER
        Assert.Throws<PyTypeError>(() => root.Invoke([], [], []));
#else
        Assert.Throws<PyNotImplementedError>(() => root.Invoke([], [], []));
#endif
#if NATIVE_UTF8_BUFFER_SUBCLASS
        Assert.Same(root, PyRuntimeBases.Validate(root));
#else
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(root));
#endif
    }

    [Theory]
    [InlineData("wt", true)]
    [InlineData("wb", false)]
    public void CompressionModeNotExtensionDeterminesIdentity(string mode, bool text)
    {
        string file = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString("N") + (text ? ".bin" : ".txt"));
        try
        {
            var stream = Assert.IsType<PyGzipFile>(PyGzipFile.Open([file, mode, 9L, null, null, null]));
            void Check()
            {
                var root = PyTextStreamIdentity.Type;
                Assert.Equal(text, root.Accepts(stream));
                Assert.Equal(text, ReferenceEquals(root, PyObject.TypeOf(stream)));
                if (text) Assert.Same(root, stream.GetAttr("__class__"));
            }
            try { Check(); }
            finally { PyOps.CallValue(stream.GetAttr("close"), [], [], []); }
            Check();
        }
        finally { File.Delete(file); }
    }
}

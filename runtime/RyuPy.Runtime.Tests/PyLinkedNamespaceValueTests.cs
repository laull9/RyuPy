// 只读取实际公开的类域/模块绑定；不推断未知描述符，也不改变函数的接收者协议。
using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedNamespaceValueTests
{
    [Theory]
    [InlineData("builtin")]
    [InlineData("builtin-type")]
    [InlineData("wrong-kind")]
    [InlineData("unknown-type")]
    [InlineData("function")]
    [InlineData("scalar")]
    [InlineData("wide")]
    [InlineData("none")]
    [InlineData("decoy")]
    [InlineData("class")]
    [InlineData("cached")]
    public void ReadsTheValueOnceAndRejectsUnprovedProtocols(string mode)
    {
        string module = "read_value_" + Guid.NewGuid().ToString("N");
        object stored = mode switch
        {
            "builtin" => PyOps.BuiltinFunction("len"),
            "builtin-type" => PyOps.TypeObject("dict"),
            "wrong-kind" => PyOps.BuiltinFunction("dict"),
            "unknown-type" => PyType.Get("uncertified_native_shape"),
            "function" => PyNativeFunctions.Create("map", [], [], 0, _ => PyNone.Instance),
            "scalar" => "token",
            "wide" => new BigInteger(long.MaxValue) + 2,
            "none" => PyNone.Instance,
            "decoy" => new PyBuiltinFunction("dict"),
            "class" => new PyClass("dict"),
            _ => PyCachedProperty.Type,
        };
        object? Get(string key) => key == "__name__" ? module
            : key == "read" ? stored : throw new PyAttributeError(key);
        PyModuleGet get = Get;
        var code = PyTraceback.CreateCodeSource(module, module + ".py", get);
        PyModules.Register(module, "", module + ".py", () =>
        {
            var owner = PyTraceback.CreateModuleExecutionSourceWithCode(code, null);
            long cookie = PyTraceback.PushFrameWithOrigin(module + ".py", "<module>", owner);
            try
            {
                var cls = (PyClass)PyOps.PrepareSiblingClass("Root", [], "@linked:@live:" + module + "#Root");
                if (mode is "function" or "decoy" or "class" or "cached" or "wrong-kind" or "unknown-type")
                    Assert.Throws<PyNotImplementedError>(() => PyOps.CaptureLinkedNamespaceValue(cls, "read"));
                else Assert.Same(stored, PyOps.CaptureLinkedNamespaceValue(cls, "read"));
                Assert.Throws<PyNameError>(() => PyOps.CaptureLinkedNamespaceValue(cls, "absent_name"));
                cls.SetAttr("read", 71L);
                Assert.Equal(71L, PyOps.CaptureLinkedNamespaceValue(cls, "read"));
                PyOps.FinalizeOrdinaryClass(cls);
                Assert.Throws<PyNotImplementedError>(() => PyOps.CaptureLinkedNamespaceValue(cls, "read"));
            }
            finally { PyTraceback.PopTo(cookie); }
        }, get, (_, _, _) => throw new InvalidOperationException());
        PyModules.Import(module);
    }
}

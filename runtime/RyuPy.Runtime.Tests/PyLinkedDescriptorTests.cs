using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedDescriptorTests
{
    [Theory]
    [InlineData("cached")]
    [InlineData("cached-decoy")]
    [InlineData("builtin")]
    [InlineData("module-first")]
    [InlineData("class-first")]
    [InlineData("decoy")]
    [InlineData("dynamic-shadow")]
    [InlineData("other-builtins")]
    [InlineData("default-dict")]
    public void CapturesTheObjectAtTheDefinitionNotAnOperationByItsSpelling(string mode)
    {
        string module = "desc_" + Guid.NewGuid().ToString("N");
        object realProperty = PyOps.BuiltinFunction("property"), realClass = PyOps.BuiltinFunction("classmethod");
        var decoy = new PyBuiltinFunction("property"); // 同展示名字，不是规范对象。
        object? exported = mode is "module-first" or "class-first" ? realClass
            : mode == "cached" ? PyCachedProperty.Type
            : mode == "cached-decoy" ? new PyBuiltinFunction("cached_property")
            : mode == "decoy" ? decoy : null;
        object? Get(string key) => key == "__name__" ? module
            : key == "__builtins__" && mode == "other-builtins" ? new PyDict()
            : key == "__builtins__" && mode == "default-dict" ? PyModuleBuiltins.Default
            : key == "property" && exported is not null ? exported : throw new PyAttributeError(key);
        PyModuleGet get = Get;
        var code = PyTraceback.CreateCodeSource(module, module + ".py", get);
        PyModules.Register(module, "", module + ".py", () =>
        {
            var owner = PyTraceback.CreateModuleExecutionSourceWithCode(code, null);
            long cookie = PyTraceback.PushFrameWithOrigin(module + ".py", "<module>", owner);
            try
            {
                var cls = (PyClass)PyOps.PrepareSiblingClass("Root", [], "@linked:@live:" + module + "#Root");
                if (mode == "class-first") cls.SetAttr("property", realProperty);
                if (mode == "dynamic-shadow") PyModules.Import(module).DynamicAttributes["property"] = decoy;
                if (mode == "cached")
                    Assert.Same(PyCachedProperty.Type, PyOps.CaptureLinkedDescriptor(cls, "property", true));
                if (mode == "cached-decoy")
                    Assert.Throws<PyNotImplementedError>(() => PyOps.CaptureLinkedDescriptor(cls, "property", true));
                if (mode is "decoy" or "dynamic-shadow" or "other-builtins" or "cached" or "cached-decoy")
                    Assert.Throws<PyNotImplementedError>(() => PyOps.CaptureLinkedDescriptor(cls, "property"));
                else Assert.Same(mode == "module-first" ? realClass : realProperty, PyOps.CaptureLinkedDescriptor(cls, "property"));
                PyOps.FinalizeOrdinaryClass(cls);
                Assert.Throws<PyNotImplementedError>(() => PyOps.CaptureLinkedDescriptor(cls, "property"));
            }
            finally { PyTraceback.PopTo(cookie); }
        }, get, (_, _, _) => throw new InvalidOperationException());
        PyModules.Import(module);
    }
}

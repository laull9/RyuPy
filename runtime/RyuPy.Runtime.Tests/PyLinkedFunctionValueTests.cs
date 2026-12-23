// 硬来源/真实执行/函数对象三重凭据；不会根据可写 __name__、__module__ 或公共导出名推断函数协议。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedFunctionValueTests
{
    [Theory]
    [InlineData("current")]
    [InlineData("stale")]
    [InlineData("unsigned")]
    [InlineData("other-key")]
    [InlineData("other-module")]
    [InlineData("plain")]
    public void RequiresAnActualSelectedDefinitionFromTheCurrentCompletedExecution(string mode)
    {
        string prefix = "linked_function_" + Guid.NewGuid().ToString("N");
        string src = prefix + "_src", user = prefix + "_user";
        PyFunction? failed = null, fresh = null;
        PyFunction New() => PyNativeFunctions.Create("same", ["x"], [], 1, a => a[0]);
        var unsigned = New();
        PyModuleGet sg = k => k == "__name__" ? src : k == "same" ? fresh : throw new PyAttributeError(k);
        object sc = PyTraceback.CreateCodeSource(src, src + ".py", sg);
        PyModules.Register(src, "", src + ".py", () =>
        {
            var origin = PyTraceback.CreateModuleExecutionSourceWithCode(sc, null);
            long token = PyTraceback.PushFrameWithOrigin(src + ".py", "<module>", origin);
            try
            {
                fresh = New();
                PyOps.FunctionDefinitionWithSource(fresh.Signature, "same", 1L, sc);
                PyOps.PublishLinkedFunction(fresh, "same");
                Assert.Throws<PyNotImplementedError>(() => PyOps.PublishLinkedFunction(fresh, "same"));
                Assert.False(PyModules.IsCommittedPlainDefinition(src, "same", fresh));
                if (failed is null) { failed = fresh; throw new PyValueError("retry"); }
            } finally { PyTraceback.PopTo(token); }
        }, sg, (_, _, _) => throw new InvalidOperationException());
        Assert.Throws<PyValueError>(() => PyModules.Import(src));
        PyModules.Import(src);
        Assert.NotSame(failed, fresh);
        PyOps.FunctionDefinitionWithSource(unsigned.Signature, "same", 1L, sc);
        object value = mode == "stale" ? failed! : mode == "unsigned" ? unsigned : mode == "plain" ? 223L : fresh!;
        PyModuleGet cg = k => k == "__name__" ? user : k == "alias" ? value : throw new PyAttributeError(k);
        var cc = PyTraceback.CreateCodeSource(user, user + ".py", cg);
        PyModules.Register(user, "", user + ".py", () =>
        {
            var origin = PyTraceback.CreateModuleExecutionSourceWithCode(cc, null);
            long token = PyTraceback.PushFrameWithOrigin(user + ".py", "<module>", origin);
            try
            {
                var cls = (PyClass)PyOps.PrepareSiblingClass("Root", [], "@linked:@live:" + user + "#Root");
                object? Capture() => PyOps.CaptureLinkedFunctionValue(cls, "alias", mode == "other-module" ? user : src,
                    mode == "other-key" ? "elsewhere" : "same");
                if (mode is "current" or "plain") Assert.Same(value, Capture());
                else Assert.Throws<PyNotImplementedError>(Capture);
                PyOps.FinalizeOrdinaryClass(cls);
                Assert.Throws<PyNotImplementedError>(Capture);
            } finally { PyTraceback.PopTo(token); }
        }, cg, (_, _, _) => throw new InvalidOperationException());
        PyModules.Import(user);
    }
}

// 真实运行时类体完成点的测试；不授予 NativeAOT 新布局，也不把手工载体记成包内函数执行。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyNativeClassPublicationTests
{
    private static void InModule(Action<ModuleExecutionSource> body)
    {
        var code = PyTraceback.CreateCodeSource("same", "same.py", _ => "same");
        var owner = (ModuleExecutionSource)PyTraceback.CreateModuleExecutionSourceWithCode(code, null);
        long depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin("same.py", "<module>", owner);
            body(owner);
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    private static PyClass Start(string name, string keys = "", params object?[] bases) =>
        (PyClass)PyOps.PrepareSiblingClass(name, bases, keys);

    private static PyClass Finish(PyClass value)
    {
        PyOps.FinalizeOrdinaryClass(value);
        return value;
    }

    [Fact]
    public void FailedAndAbandonedBodiesDoNotPublishOrPoisonTheRetry() => InModule(owner =>
    {
        var abandoned = Start("Root");
        var failing = Start("Root");
        failing.SetAttr("__new__", PyType.Get("int"));
        Assert.Throws<PyNotImplementedError>(() => Finish(failing));
        Assert.False(owner.NativeSiblingBases!.ContainsKey("Root"));
        var replacement = Finish(Start("Root"));
        Assert.Throws<PyNotImplementedError>(() => Finish(abandoned));
        Assert.Same(replacement, owner.NativeSiblingBases["Root"]);
        Assert.Throws<PyNotImplementedError>(() => Start("Wrong", "Root", abandoned));
        Finish(Start("Child", "Root", replacement));
    });

    [Fact]
    public void RetriedModuleCannotFinalizeAnotherExecutionsClass() => InModule(owner =>
    {
        var pending = Start("Base");
        InModule(retry =>
        {
            Assert.Throws<PyNotImplementedError>(() => Finish(pending));
            Assert.Null(retry.NativeSiblingBases);
        });
        Assert.False(owner.NativeSiblingBases!.ContainsKey("Base"));
        Finish(Start("Base"));
    });

    [Fact]
    public void AbcBasesRemainPrivateUntilFinalizedAndCannotBorrowAName() => InModule(owner =>
    {
        var root = PyAbc.RootType("Sequence");
        var pending = new PyClass("View");
        PyAbc.GuardNativeSequenceBases(pending, [root]);
        pending.PrepareMultipleBases([root]);
        Assert.Null(owner.NativeSequenceBases);
        Assert.Throws<PyNotImplementedError>(() => PyAbc.GuardNativeSequenceBases(new PyClass("Child"), [pending]));
        Finish(pending);
        PyAbc.GuardNativeSequenceBases(new PyClass("Child"), [pending]);
        var imposter = new PyClass("View");
        PyAbc.GuardNativeSequenceBases(imposter, [root]);
        imposter.PrepareMultipleBases([PyAbc.RootType("Mapping")]);
        Assert.Throws<PyNotImplementedError>(() => Finish(imposter));
        Assert.Same(pending, Assert.Single(owner.NativeSequenceBases!));
    });

    [Fact]
    public void FrozenDiamondAndAbcOrderAreObservableWithoutSpecialBaseBypass() => InModule(owner =>
    {
        var top = Finish(Start("ParamType"));
        var shared = Finish(Start("Numeric", "ParamType", top));
        var left = Finish(Start("Bounds", "Numeric", shared));
        var right = Finish(Start("Integer", "Numeric", shared));
        object?[] bases = [left, right];
        var leaf = Start("Range", "Bounds,Integer", bases);
        bases[0] = right;
        Assert.False(owner.NativeSiblingBases!.ContainsKey("Range"));
        Assert.Equal(new object?[] { left, right }, Finish(leaf).DirectBasesTuple().Items);
        Assert.Same(leaf, owner.NativeSiblingBases["Range"]);
        var mapping = PyAbc.RootType("Mapping");
        var set = PyAbc.RootType("Set");
        foreach (var (first, second) in new[] { (mapping, set), (set, mapping) })
        {
            PyClass view = Finish((PyClass)PyOps.PrepareOrdinaryMiClass("View", [first, second]));
            Assert.True(view.TryLookup("__eq__", out var declaring, out _));
            Assert.Same(first, declaring);
        }
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(PyTextStreamIdentity.Type));
    });
}

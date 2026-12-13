#if NATIVE_INSPECT_KINDS
// 受信发布与查询的运行时合同；真正发射由独立 CLI 门证明。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyNativeInspectKindsTests
{
    private static PyFunction Make(long kind)
    {
        var signature = PySignature.Create("f", [], [], []);
        var source = PyTraceback.CreateCodeSource("unit", "unit.py", null);
        PyOps.FunctionDefinitionWithSource(signature, "f", 1, source);
        var f = new PyFunction("f", signature, (_, _, _, _) => throw new Xunit.Sdk.XunitException("executed"), []);
        PyOps.FunctionIntrospectionKind(f, kind);
        return f;
    }

    private static bool Is(string name, object? value) =>
        Assert.IsType<bool>(PyOps.CallValue(PyInspectModule.Export(name), [value], [], []));

    [Theory]
    [InlineData(16)]
    [InlineData(17)]
    [InlineData(18)]
    [InlineData(19)]
    [InlineData(20)]
    public void CompilerTagsRemainSeparateFromProvider(long code)
    {
        var f = Make(code);
        Assert.False(PyInspectFunctionKind.IsOrdinaryModule(f));
        PyObject.SetAttr(f, "__name__", "forged");
        PyObject.SetAttr(f, "__qualname__", "forged");
        PyObject.SetAttr(f, "__wrapped__", Make(18));
        var bound = new PyBoundMethod(new PyClass("Owner"), new object(), f);
        var partial = new PyPartial(f, [], [], []);
        foreach (object obj in new object[] { f, bound, partial })
        {
            Assert.Equal(obj != partial, Is("isroutine", obj));
            Assert.Equal(code == 17, Is("isgeneratorfunction", obj));
            Assert.Equal(code == 18, Is("iscoroutinefunction", obj));
            Assert.Equal(code == 19, Is("isasyncgenfunction", obj));
        }
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", new PyPartial(bound, [], [], [])));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(f, "__code__", new object()));
        Assert.Equal(code == 18, Is("iscoroutinefunction", f));
        Assert.Throws<PyRuntimeError>(() => PyOps.FunctionIntrospectionKind(f, 16));
        Assert.Throws<PyRuntimeError>(() => PyOps.FunctionIntrospectionKind(f, 0));
    }

    [Fact]
    public void NoGuessForMissingCodeUntrustedMetadataOrAnotherFunctionWithSameSignature()
    {
        var f = Make(18);
        var fake = new PyFunction("f", f.Signature, f.Body, []);
        var raw = new PyFunction("f", PySignature.Create("f", [], [], []), f.Body, []);
        Assert.Throws<PyNotImplementedError>(() => PyOps.FunctionIntrospectionKind(raw, 18));
        Assert.Throws<PyValueError>(() => PyOps.FunctionIntrospectionKind(raw, 21));
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", fake));
        Assert.Throws<PyNotImplementedError>(() => Is("isgeneratorfunction", raw));
        Assert.Throws<PyNotImplementedError>(() => Is("isasyncgenfunction", new PyDict()));
        Assert.Throws<PyNotImplementedError>(() => Is("isroutine", Make(0)));
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", Make(2)));
        var sync = Make(16);
        PyObject.SetAttr(sync, "_is_coroutine_marker", true);
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", sync));
    }

    [Fact]
    public void PartialMethodMarkersAreNotAssumedToMatchAcrossVersions()
    {
        var f = Make(16);
        var p = new PyPartial(f, [], [], []);
        p.SetAttr("__partialmethod__", Make(18));
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", p));
        PyObject.SetAttr(f, "__partialmethod__", Make(18));
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", f));
        Assert.Equal(0, PyInspectModule.BridgeIdentity(PyInspectModule.Export("iscoroutinefunction")));
    }

#if NATIVE_FROZEN_FORWARD
    [Fact]
    public void RealForwardSwapInvalidatesTheOldStampAndRestoringCodeRecoversIt()
    {
        var instance = Make(20);
        Assert.Throws<PyNotImplementedError>(() => PyOps.RegisterForwardSignature(instance.Signature, 1));
        var source = PyTraceback.CreateCodeSource("unit", "unit.py", _ => throw new Xunit.Sdk.XunitException("getter"));
        static object Entry(PyFunction f, object?[] args, string[] names, object?[] values) => 1L;
        PyFunction Build(long role)
        {
            var sig = PySignature.Create("f", [], [], []);
            PyOps.FunctionDefinitionWithSource(sig, "f", role, source);
            PyOps.RegisterForwardSignature(sig, role);
            var function = new PyFunction("f", sig, Entry, [], false);
            PyOps.FunctionIntrospectionKind(function, 20);
            return function;
        }
        var original = Build(1);
        var replacement = Build(2);
        var before = PyObject.GetAttr(original, "__code__");
        var next = PyObject.GetAttr(replacement, "__code__");
        var partial = new PyPartial(original, [], [], []);
        Assert.True(Is("isroutine", original));
        PyObject.SetAttr(original, "__code__", next);
        Assert.Same(next, PyObject.GetAttr(original, "__code__"));
        Assert.Throws<PyNotImplementedError>(() => Is("isroutine", original));
        Assert.Throws<PyNotImplementedError>(() => Is("iscoroutinefunction", partial));
        Assert.True(Is("isroutine", replacement));
        PyObject.SetAttr(original, "__code__", before);
        Assert.True(Is("isroutine", original));
        Assert.False(Is("iscoroutinefunction", partial));
    }
#endif

    private sealed class Provider : IPyModuleProvider
    {
        public bool Owns(string name) => false;
        public object? SystemAttribute(string name) => null;
        public PyModule Import(string name) => throw new NotSupportedException();
        public void Registered(string name) { }
        public void Initializing(PyModule module) { }
        public void Failed(string name) { }
    }

    [Fact]
    public void ProviderNeitherAcquiresNativeQueriesNorReusesHeldAliases()
    {
        var f = Make(18);
        object held = PyInspectModule.Export("iscoroutinefunction");
        var provider = new Provider();
        PyProvider.Install(provider);
        try
        {
            Assert.Throws<PyAttributeError>(() => PyInspectModule.Export("iscoroutinefunction"));
            Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(held, [f], [], []));
            Assert.Throws<PyNotImplementedError>(() => Make(18));
            Assert.True(PyInspectFunctionKind.IsOrdinaryModule(Make(0)));
            Assert.Equal(15, PyInspectModule.BridgeIdentity(PyInspectModule.Export("signature")));
        }
        finally { PyProvider.Remove(provider); }
        Assert.Same(held, PyInspectModule.Export("iscoroutinefunction"));
        Assert.True(Is("iscoroutinefunction", f));
    }

    [Fact]
    public void RealBinderAndKeywordNames()
    {
        object predicate = PyInspectModule.Export("isroutine");
        var f = Make(18);
        Assert.True(Assert.IsType<bool>(PyOps.CallValue(predicate, [], ["object"], [f])));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(predicate, [], ["obj"], [f]));
        object coroutine = PyInspectModule.Export("iscoroutinefunction");
        Assert.True(Assert.IsType<bool>(PyOps.CallValue(coroutine, [], ["obj"], [f])));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(coroutine, [f], ["obj"], [f]));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(coroutine, [], [], []));
    }
}
#endif

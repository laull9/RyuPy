// sys.exc_info 只消费真实处理链；宿主、遗留显示栈和外部执行域不能伪造三元组。
using System;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PySysExceptionInfoTests
{
    private const string File = "sys_exc_info_test.py";

    private static long PushKnown()
    {
        // 同一编译器冷登记 ABI；getter 不应在异常查询中运行。
        object source = PyTraceback.CreateLegacyCodeSourceV1("sys_exc_info_test", File,
            _ => throw new InvalidOperationException("exception query must not run a globals getter"));
        object origin = PyTraceback.CreateModuleExecutionSourceWithCode(source, null);
        return PyTraceback.PushFrameWithOrigin(File, "<module>", origin);
    }

    [Fact]
    public void RealHandlerQueryPreservesValueTypeTracebackAndContext()
    {
        PyTraceback.Reset();
        Assert.Null(PyErrors.Current);
        long depth = PushKnown();
        object? previous = PyErrors.EnterHandler(null);
        try
        {
            var none = PySystem.ReadNativeExceptionInfo();
            Assert.Equal(new object?[] { PyNone.Instance, PyNone.Instance, PyNone.Instance }, none.Items);
            Assert.NotSame(none, PySystem.ReadNativeExceptionInfo());
            PyTraceback.SetLine(4);
            var outer = new PyValueError("outer");
            PyErrors.PrepareExplicitRaise(outer);
            PyOps.TracebackReceive(outer, depth);
            object? old = PyErrors.EnterHandler(outer);
            try
            {
                var a = PySystem.ReadNativeExceptionInfo();
                Assert.Same(PyObject.TypeOf(outer), a.Items[0]);
                Assert.Same(outer, a.Items[1]);
                var head = Assert.IsType<PyNativeTraceback>(a.Items[2]);
                Assert.Same(PyErrors.ExceptionTraceback(outer), head);
                var b = PySystem.ReadNativeExceptionInfo();
                Assert.NotSame(a, b);
                Assert.Same(head, b.Items[2]);
                PyTraceback.SetLine(9);
                var inner = new PyKeyError("inner");
                PyErrors.PrepareExplicitRaise(inner);
                PyOps.TracebackReceive(inner, depth);
                object? restored = PyErrors.EnterHandler(inner);
                try
                {
                    var current = PySystem.ReadNativeExceptionInfo();
                    Assert.Same(inner, current.Items[1]);
                    Assert.Same(PyErrors.ExceptionTraceback(inner), current.Items[2]);
                    Assert.NotSame(head, current.Items[2]);
                    Assert.Same(outer, inner.Context);
                }
                finally { PyErrors.LeaveHandler(restored); }
                Assert.Same(outer, PySystem.ReadNativeExceptionInfo().Items[1]);
                Assert.Same(head, PySystem.ReadNativeExceptionInfo().Items[2]);
                Assert.Same(outer, PyErrors.Current);
                Assert.Equal(depth, PyTraceback.CaptureDepth());
            }
            finally { PyErrors.LeaveHandler(old); }
            Assert.Equal(none.Items, PySystem.ReadNativeExceptionInfo().Items);
        }
        finally { PyErrors.LeaveHandler(previous); PyTraceback.PopTo(depth); }
    }

    [Fact]
    public void UnknownHostLegacyAndProviderStateAreRefusedWithoutMutation()
    {
        PyTraceback.Reset();
        Assert.Null(PyErrors.Current);
        Assert.Throws<PyNotImplementedError>(() => PySystem.ReadNativeExceptionInfo());
        long unknown = PyTraceback.PushFrame(File, "host");
        try { Assert.Throws<PyNotImplementedError>(() => PySystem.ReadNativeExceptionInfo()); }
        finally { PyTraceback.PopTo(unknown); }
        long depth = PushKnown();
        var legacy = new PyValueError("legacy") { Frames = [new(File, "legacy", 3)] };
        object? old = PyErrors.EnterHandler(legacy);
        try
        {
            Assert.Throws<PyNotImplementedError>(() => PySystem.ReadNativeExceptionInfo());
            Assert.Same(legacy, PyErrors.Current);
            Assert.Null(legacy.NativeTraceback);
            Assert.Single(legacy.Frames);
            Assert.Equal(depth, PyTraceback.CaptureDepth());
        }
        finally { PyErrors.LeaveHandler(old); PyTraceback.PopTo(depth); }

        // 已存在真实native链也不能认证被绑定的外部对象；不触发foreign getter/转换。
        depth = PushKnown();
        var foreign = new PyValueError("external");
        PyTraceback.SetLine(14);
        PyErrors.PrepareExplicitRaise(foreign);
        PyOps.TracebackReceive(foreign, depth);
        var external = new PyForeignModuleStateTests.ForeignModule();
        foreign.ForeignObject = external;
        old = PyErrors.EnterHandler(foreign);
        try
        {
            var head = foreign.NativeTraceback!.Head;
            Assert.NotNull(head);
            Assert.Throws<PyNotImplementedError>(() => PySystem.ReadNativeExceptionInfo());
            Assert.Same(foreign, PyErrors.Current);
            Assert.Same(external, foreign.ForeignObject);
            Assert.Same(head, foreign.NativeTraceback.Head);
        }
        finally { PyErrors.LeaveHandler(old); PyTraceback.PopTo(depth); }

        var provider = new RejectingProvider();
        PyProvider.Install(provider);
        try { Assert.Throws<PyNotImplementedError>(() => PySystem.ReadNativeExceptionInfo()); }
        finally { PyProvider.Remove(provider); }
        Assert.Null(PyErrors.Current);
    }

#if !TRACE_ADAPTER_TEST
    [Fact]
    public void TraceV1ObservationDoesNotOpenLegacyPropagation()
    {
        PyTraceback.Reset(); PyErrors.LeaveHandler(null); PyAtexit.Clear();
        PySystem.Initialize(File, []);
        PyTraceProduct.Enter(1);
        try
        {
            var info = Assert.Throws<PyNotImplementedError>(() => PySystem.ReadNativeExceptionInfo());
            var guard = Assert.Throws<PyNotImplementedError>(() => PyTracebackModule.RequireObservationAllowed());
            Assert.Equal("traceback observation is not supported in trace V1", info.PyMessage);
            Assert.Equal(info.PyMessage, guard.PyMessage);
            Assert.Null(PyErrors.Current);
            Assert.Equal(0, PyTraceback.CaptureDepth());
        }
        finally { PyTraceProduct.Exit(); }
    }
#endif

    private sealed class RejectingProvider : IPyModuleProvider
    {
        public bool Owns(string name) => throw new InvalidOperationException();
        public object? SystemAttribute(string name) => throw new InvalidOperationException();
        public PyModule Import(string name) => throw new InvalidOperationException();
        public void Registered(string name) => throw new InvalidOperationException();
        public void Initializing(PyModule module) => throw new InvalidOperationException();
        public void Failed(string name) => throw new InvalidOperationException();
    }
}

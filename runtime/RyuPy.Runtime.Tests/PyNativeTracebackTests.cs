// 原生traceback的真实catch边界、激活身份、可写尾链和正常帧路径零分配保护。
using RyuPy.Runtime;
using Xunit;
using Xunit.Abstractions;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyNativeTracebackTests : IDisposable
{
    private readonly object? previous = PyErrors.EnterHandler(null);
    private readonly ITestOutputHelper output;
    public PyNativeTracebackTests(ITestOutputHelper output)
    { this.output = output; PyTraceback.Reset(); }
    public void Dispose() { PyTraceback.Reset(); PyErrors.LeaveHandler(previous); }

    private static PyNativeTraceback Trace(PyBaseException error) =>
        Assert.IsType<PyNativeTraceback>(PyObject.GetAttr(error, "__traceback__"));
    private static object Frame(PyNativeTraceback traceback) => PyObject.GetAttr(traceback, "tb_frame")!;
    private static object Code(object frame) => PyObject.GetAttr(frame, "f_code")!;
    private static PyFunction Origin(string name = "source")
    {
        var signature = PySignature.Create(name, [], [], []);
        var source = PyTraceback.CreateCodeSource("trace", "trace.py", _ => PyNone.Instance);
        PyOps.FunctionDefinitionWithSource(signature, name, 1, source);
        return new(name, signature, (_, _, _, _) => PyNone.Instance, []);
    }

    [Fact]
    public void ExportIsCanonicalOnlyForActualPropagationNodes()
    {
        var error = new PyValueError("failure");
        PyTraceback.PushFrameWithOrigin("trace.py", "operation", Origin("operation"));
        PyTraceback.SetLine(17);
        PyTraceback.Attach(error);
        Assert.NotEmpty(error.Frames);
        Assert.Same(PyNone.Instance, PyErrors.ExceptionTraceback(error));
        var type = PyNativeTraceback.Type;
        Assert.False(type.Accepts(error));
        Assert.False(type.Accepts(error.Frames[0]));
        Assert.False(type.Accepts(new PyInstance(new PyClass("traceback"))));
        PyErrors.PrepareExplicitRaise(error);
        var chain = Trace(error);
        Assert.True(type.Accepts(chain));
        Assert.Same(type, PyObject.TypeOf(chain));
        Assert.Same(type, PyObject.GetAttr(chain, "__class__"));
        Assert.False(type.Accepts(Frame(chain)));
        Assert.False(type.Accepts(Code(Frame(chain))));
        Assert.Throws<PyNotImplementedError>(() =>
            PyOps.CallValue(type, [chain, Frame(chain), 0L, 5L], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(error, "__traceback__", PyNone.Instance));
        Assert.Same(chain, Trace(error));
    }

    [Fact]
    public void RealReceiverExcludesUnwoundDriversAndKeepsHeadIdentity()
    {
        PyTraceback.PushFrame("trace.py", "driver");
        long receiver = PyTraceback.PushFrameWithOrigin("trace.py", "operation", Origin("operation"));
        PyTraceback.SetLine(10);
        PyTraceback.PushFrameWithOrigin("trace.py", "failure", Origin("failure"));
        PyTraceback.SetLine(20);
        var error = new PyValueError("failure");
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, receiver);
        var head = Trace(error);
        Assert.Same(head, PyOps.TracebackOf(error));
        Assert.Equal("operation", PyObject.GetAttr(Code(Frame(head)), "co_name"));
        var tail = Assert.IsType<PyNativeTraceback>(PyObject.GetAttr(head, "tb_next"));
        Assert.Equal("failure", PyObject.GetAttr(Code(Frame(tail)), "co_name"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(tail, "tb_next"));
        Assert.Equal(10L, PyObject.GetAttr(head, "tb_lineno"));
        Assert.Equal(20L, PyObject.GetAttr(tail, "tb_lineno"));
    }

    [Fact]
    public void HandledFormatterConsumesFrozenNodesAndActualWritableTail()
    {
        PyTraceback.PushFrame("driver.py", "driver");
        long receiver = PyTraceback.PushFrameWithOrigin("trace.py", "receiver", Origin("receiver"));
        PyTraceback.SetLine(12);
        long leaf = PyTraceback.PushFrameWithOrigin("trace.py", "leaf", Origin("leaf"));
        PyTraceback.SetLine(24);
        var error = new PyValueError("failure");
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, receiver);
        PyTraceback.PopTo(leaf);
        object? token = PyErrors.EnterHandler(error);
        try
        {
            PyTraceback.SetLine(36);
            var head = Trace(error);
            var tail = Assert.IsType<PyNativeTraceback>(PyObject.GetAttr(head, "tb_next"));
            string full = String.Concat(PyTraceback.FormatHandledParts(error, null, true));
            Assert.Contains("line 12, in receiver", full);
            Assert.Contains("line 24, in leaf", full);
            Assert.DoesNotContain("line 36", full);
            Assert.DoesNotContain("driver", full);
            Assert.Contains("line 12, in receiver", String.Concat(PyTraceback.FormatHandledParts(error, 1, true)));
            Assert.Contains("line 24, in leaf", String.Concat(PyTraceback.FormatHandledParts(error, -1, true)));
            PyObject.SetAttr(head, "tb_next", PyNone.Instance);
            string shortened = String.Concat(PyTraceback.FormatHandledParts(error, null, true));
            Assert.Contains("line 12, in receiver", shortened);
            Assert.DoesNotContain("in leaf", shortened);
            PyObject.SetAttr(head, "tb_next", tail);
            Assert.Equal(full, String.Concat(PyTraceback.FormatHandledParts(error, null, true)));
            // 未捕获报告和既有直接文本接口没有改观察源。
            Assert.Contains("driver", PyTraceback.Format(error));
            Assert.Contains("driver", PyTraceback.FormatSingle(error));
        }
        finally { PyErrors.LeaveHandler(token); }
    }

    [Theory]
    [InlineData("no-receive")]
    [InlineData("wrong-receiver")]
    [InlineData("guard")]
    [InlineData("invalid-receive")]
    [InlineData("unknown-origin")]
    [InlineData("wrong-file")]
    public void HandledFormatterRequiresRealMatchedReceiverAndEveryCodeSource(string shape)
    {
        PyTraceback.PushFrame("driver.py", "driver");
        long receiver = PyTraceback.PushFrameWithOrigin("trace.py", "receiver", Origin("receiver"));
        PyTraceback.SetLine(11);
        long leaf = shape == "unknown-origin"
            ? PyTraceback.PushFrame("trace.py", "leaf")
            : PyTraceback.PushFrameWithOrigin(shape == "wrong-file" ? "other.py" : "trace.py", "leaf", Origin("leaf"));
        PyTraceback.SetLine(22);
        var error = new PyValueError("failure");
        PyErrors.PrepareExplicitRaise(error);
        if (shape != "no-receive") PyTraceback.ReceiveException(error, receiver);
        if (shape == "invalid-receive") PyTraceback.ReceiveException(error, 0);
        if (shape != "wrong-receiver") PyTraceback.PopTo(leaf);
        object? token = shape == "guard" ? PyErrors.EnterHandlerGuard(error) : PyErrors.EnterHandler(error);
        try
        {
            Assert.Equal(String.Concat(PyTraceback.FormatParts(error, null, true)),
                String.Concat(PyTraceback.FormatHandledParts(error, null, true)));
            Assert.Contains("driver", String.Concat(PyTraceback.FormatHandledParts(error, null, true)));
        }
        finally { PyErrors.LeaveHandler(token); }
    }

    [Fact]
    public void UnknownCauseKeepsWholeLegacyChainUnlessChainDisabled()
    {
        PyTraceback.PushFrame("driver.py", "driver");
        long receiver = PyTraceback.PushFrameWithOrigin("trace.py", "receiver", Origin("receiver"));
        PyTraceback.SetLine(10);
        var cause = new PyValueError("legacy");
        PyTraceback.Attach(cause);
        var error = new PyRuntimeError("failure");
        error.WithCause(cause);
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, receiver);
        object? token = PyErrors.EnterHandler(error);
        try
        {
            Assert.Equal(String.Concat(PyTraceback.FormatParts(error, null, true)),
                String.Concat(PyTraceback.FormatHandledParts(error, null, true)));
            string single = String.Concat(PyTraceback.FormatHandledParts(error, null, false));
            Assert.DoesNotContain("driver", single);
            Assert.DoesNotContain("legacy", single);
            Assert.Contains("line 10, in receiver", single);
        }
        finally { PyErrors.LeaveHandler(token); }
    }

    [Fact]
    public void HandledFormatterRendersEachExceptionOnceInOldOrderAndKeepsRenderFailureGuard()
    {
        PyTraceback.PushFrame("driver.py", "driver");
        long receiver = PyTraceback.PushFrameWithOrigin("trace.py", "receiver", Origin("receiver"));
        var observed = new List<string>();
        var cause = new CountingMessage("ValueError", "cause", observed, fail: true);
        PyTraceback.SetLine(11);
        PyErrors.PrepareExplicitRaise(cause);
        PyTraceback.ReceiveException(cause, receiver);
        object? prior = PyErrors.EnterHandler(cause);
        PyErrors.LeaveHandler(prior);

        var error = new CountingMessage("RuntimeError", "outer", observed, fail: false);
        error.WithCause(cause);
        PyTraceback.SetLine(22);
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, receiver);
        object? token = PyErrors.EnterHandler(error);
        try
        {
            string old = String.Concat(PyTraceback.FormatParts(error, null, true));
            Assert.Equal(new[] { "cause", "outer" }, observed);
            Assert.Contains("ValueError: <exception str() failed>", old);
            observed.Clear();
            string actual = String.Concat(PyTraceback.FormatHandledParts(error, null, true));
            Assert.Equal(new[] { "cause", "outer" }, observed);
            Assert.Contains("line 11, in receiver", actual);
            Assert.Contains("line 22, in receiver", actual);
            Assert.DoesNotContain("driver", actual);
            Assert.Contains("ValueError: <exception str() failed>", actual);
            Assert.Contains("RuntimeError: outer", actual);
            Assert.Same(error, PyErrors.Current);
        }
        finally { PyErrors.LeaveHandler(token); }
    }

    private sealed class CountingMessage(string kind, string name, List<string> observed, bool fail)
        : PyBaseException(kind, "")
    {
        public override string PyMessage
        {
            get
            {
                observed.Add(name);
                if (fail) throw new PyRuntimeError("render failed");
                return name;
            }
        }
    }

#if !TRACE_ADAPTER_TEST
    [Fact]
    public void OldTraceV1ProjectionCannotBeAdmittedByLaterNativeReceiverOutsideScope()
    {
        PyErrors.LeaveHandler(null);
        PyAtexit.Clear();
        PySystem.Initialize("traceback-module-test.py", []);
        var error = new PyValueError("V1 bound");
        PyTraceProduct.Enter(1);
        try
        {
            long v1 = PyTraceback.PushFrame("v1.py", "v1_receiver");
            PyTraceback.SetLine(7);
            PyTraceProduct.Explicit(error);
            PyTraceProduct.Handle(error, v1);
            Assert.NotEmpty(error.Frames);
            Assert.False(error.OwnsLegacyFrameStorage(error.Frames));
        }
        finally
        {
            if (error.TraceProductBinding?.Owner.Snapshot.PendingCount is not null)
                PyTraceProduct.Suppress(error);
            PyTraceback.Reset();
            PyTraceProduct.Exit();
        }
        // 真正已退出的V1绑定仍投影原历史，后续宿主native入口不能授予新文本观察。
        long receiver = PyTraceback.PushFrameWithOrigin("trace.py", "receiver", Origin("receiver"));
        PyTraceback.SetLine(12);
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, receiver);
        object? token = PyErrors.EnterHandler(error);
        try
        {
            Assert.True(error.NativeTraceback!.MatchedReceiver);
            Assert.False(error.OwnsLegacyFrameStorage(error.Frames));
            string existing = String.Concat(PyTraceback.FormatParts(error, null, true));
            string actual = String.Concat(PyTraceback.FormatHandledParts(error, null, true));
            Assert.Equal(existing, actual);
            Assert.Contains("v1_receiver", actual);
            Assert.DoesNotContain("trace.py", actual);
        }
        finally { PyErrors.LeaveHandler(token); }
    }
#endif

    [Fact]
    public void SameDepthLaterCallGetsNewFrameButSameCompiledCode()
    {
        var origin = Origin();
        long firstDepth = PyTraceback.PushFrameWithOrigin("trace.py", "source", origin);
        PyTraceback.SetLine(12);
        var firstError = new PyValueError("one");
        PyErrors.PrepareExplicitRaise(firstError);
        object first = Frame(Trace(firstError));
        PyTraceback.PopTo(firstDepth);
        PyTraceback.PushFrameWithOrigin("trace.py", "source", origin);
        PyTraceback.SetLine(14);
        var secondError = new PyValueError("two");
        PyErrors.PrepareExplicitRaise(secondError);
        object second = Frame(Trace(secondError));
        Assert.NotSame(first, second);
        Assert.Same(Code(first), Code(second));
        Assert.Equal(12L, PyObject.GetAttr(first, "f_lineno"));
        Assert.Equal(14L, PyObject.GetAttr(second, "f_lineno"));
    }

    [Fact]
    public void GeneratorResumePreservesFrameIdentityAndFrozenNodeLines()
    {
        PyNativeTraceback? before = null, after = null;
        var generator = new PyGenerator(raw =>
        {
            var slots = (object?[])raw;
            var error = new PyValueError("observed");
            PyTraceback.SetLine((long)slots[0]! == 0 ? 20 : 30);
            PyErrors.PrepareExplicitRaise(error);
            if ((long)slots[0]! == 0) { before = Trace(error); slots[0] = 1L; return "waiting"; }
            after = Trace(error); slots[0] = -1L; return PyNone.Instance;
        }, [0L, null, null, null], "trace.py", "generator");
        Assert.Equal("waiting", generator.Send(PyNone.Instance));
        Assert.Throws<PyStopIteration>(() => generator.Send(PyNone.Instance));
        Assert.Same(Frame(before!), Frame(after!));
        Assert.Equal(20L, PyObject.GetAttr(before!, "tb_lineno"));
        Assert.Equal(30L, PyObject.GetAttr(after!, "tb_lineno"));
        Assert.Equal(30L, PyObject.GetAttr(Frame(before!), "f_lineno"));
    }

    [Fact]
    public void TailAssignmentRejectsCyclesAndUnsupportedBytecodeIsExplicit()
    {
        PyTraceback.PushFrameWithOrigin("trace.py", "source", Origin());
        PyTraceback.SetLine(10);
        var error = new PyValueError("failure");
        PyErrors.PrepareExplicitRaise(error);
        var trace = Trace(error);
        Assert.Equal("traceback loop detected", Assert.Throws<PyValueError>(() =>
            PyObject.SetAttr(trace, "tb_next", trace)).Message);
        Assert.Throws<PyTypeError>(() => PyObject.SetAttr(trace, "tb_next", 1L));
        PyObject.SetAttr(trace, "tb_next", PyNone.Instance);
        Assert.Same(PyNone.Instance, PyObject.GetAttr(trace, "tb_next"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(trace, "tb_lasti"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(Code(Frame(trace)), "co_code"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(Frame(trace), "f_locals"));
    }

    [Fact]
    public void HostSharedSignatureDoesNotForgeCompiledCodeIdentity()
    {
        var signature = PySignature.Create("host", [], [], []);
        var first = new PyFunction("first", signature, (_, _, _, _) => 1L, []);
        var second = new PyFunction("second", signature, (_, _, _, _) => 2L, []);
        foreach (var function in new[] { first, second })
        {
            long depth = PyTraceback.PushFrameWithOrigin("host.cs", function.Name, function);
            PyTraceback.SetLine(10);
            var error = new PyValueError("host");
            PyErrors.PrepareExplicitRaise(error);
            Assert.Throws<PyNotImplementedError>(() => Code(Frame(Trace(error))));
            PyTraceback.PopTo(depth);
        }
    }

    [Fact]
    public void TracebackDataReadCannotBeShadowedAndNativeHeadWritesAreExplicitlyRejected()
    {
        var error = new PyValueError("subclass");
        error.BindPythonClass((PyClass)PyOps.MakeClass("Derived", [], null));
        PyTraceback.PushFrameWithOrigin("trace.py", "source", Origin());
        PyTraceback.SetLine(11);
        PyErrors.PrepareExplicitRaise(error);
        var head = Trace(error);
        error.UserAttributes["__traceback__"] = "shadow";
        Assert.Same(head, Trace(error));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(error, "__traceback__", PyNone.Instance));
        Assert.Throws<PyNotImplementedError>(() => PyObject.DelAttr(error, "__traceback__"));
        Assert.Same(head, Trace(error));
        error.PythonClass!.SetAttr("__traceback__", "class-shadow");
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(error, "__traceback__"));
    }

    [Fact]
    public void NormalPushLinePopRemainsAllocationFreeAfterTracebackObservation()
    {
        PyTraceback.PushFrame("trace.py", "warm");
        PyTraceback.SetLine(1);
        PyErrors.PrepareExplicitRaise(new PyValueError("warm"));
        PyTraceback.Reset();
        for (int i = 0; i < 100; i++)
        { long depth = PyTraceback.PushFrame("trace.py", "ordinary"); PyTraceback.SetLine(2); PyTraceback.PopTo(depth); }
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10000; i++)
        { long depth = PyTraceback.PushFrame("trace.py", "ordinary"); PyTraceback.SetLine(2); PyTraceback.PopTo(depth); }
        Assert.Equal(0L, GC.GetAllocatedBytesForCurrentThread() - before);
    }

    [Fact]
    public void UnobservedShallowCatchHasCompactAllocationCost()
    {
        const int count = 1000;
        var ordinary = Enumerable.Range(0, count).Select(_ => new PyValueError("ordinary")).ToArray();
        var native = Enumerable.Range(0, count).Select(_ => new PyValueError("native")).ToArray();
        long receiver = PyTraceback.PushFrame("cold.py", "receiver");
        // 两条路径都真实throw/catch、附legacy Frames；只比较新增传播元数据的分配。
        // 先预热同样入口，避免把一次性表初始化计入每异常合同。
        CatchCost([new PyValueError("warm")], receiver, false);
        CatchCost([new PyValueError("warm")], receiver, true);
        long baseline = CatchCost(ordinary, receiver, false);
        long actual = CatchCost(native, receiver, true);
        output.WriteLine("1000次真实浅catch：legacy={0}B，native={1}B，新增={2}B/异常",
            baseline, actual, (actual - baseline) / count);
        Assert.InRange(actual - baseline, 1L, count * 224L);
        var trace = Trace(native[^1]);
        Assert.Equal(11L, PyObject.GetAttr(trace, "tb_lineno"));
        var tail = Assert.IsType<PyNativeTraceback>(PyObject.GetAttr(trace, "tb_next"));
        Assert.Equal(22L, PyObject.GetAttr(tail, "tb_lineno"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(tail, "tb_next"));
    }

    private static long CatchCost(PyValueError[] errors, long receiver, bool native)
    {
        long before = GC.GetAllocatedBytesForCurrentThread();
        foreach (var error in errors)
        {
            PyTraceback.SetLine(11);
            long depth = PyTraceback.PushFrame("cold.py", "failure");
            PyTraceback.SetLine(22);
            try
            {
                throw (PyBaseException)(native ? PyErrors.PrepareExplicitRaise(error) : PyErrors.PrepareRaise(error));
            }
            catch (PyBaseException caught)
            {
                if (native) PyTraceback.ReceiveException(caught, receiver);
            }
            finally { PyTraceback.PopTo(depth); }
        }
        return GC.GetAllocatedBytesForCurrentThread() - before;
    }

    [Fact]
    public void CodeViewCacheHitsAcrossActivationsAllocateNoLookupClosures()
    {
        var origin = Origin();
        var frames = new object[100];
        var codes = new object[frames.Length];
        for (int i = 0; i < frames.Length; i++)
        {
            long depth = PyTraceback.PushFrameWithOrigin("trace.py", "source", origin);
            var error = new PyValueError("view");
            PyErrors.PrepareExplicitRaise(error);
            frames[i] = Frame(Trace(error));
            PyTraceback.PopTo(depth);
        }
        object first = Code(frames[0]);
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < frames.Length; i++) codes[i] = Code(frames[i]);
        Assert.Equal(0L, GC.GetAllocatedBytesForCurrentThread() - before);
        foreach (object code in codes) Assert.Same(first, code);
        Assert.NotSame(frames[0], frames[1]);
    }

    [Fact]
    public void TruncatedTailStaysTruncatedAcrossExplicitAndBareReraise()
    {
        long receiver = PyTraceback.PushFrame("trace.py", "receiver");
        long middle = PyTraceback.PushFrame("trace.py", "middle");
        long failure = PyTraceback.PushFrame("trace.py", "failure");
        var error = new PyValueError("failure");
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, middle);
        var original = Trace(error);
        PyObject.SetAttr(original, "tb_next", PyNone.Instance);
        PyTraceback.PopTo(failure);
        PyErrors.PrepareExplicitRaise(error);
        var explicitHead = Trace(error);
        Assert.NotSame(original, explicitHead);
        Assert.Same(original, PyObject.GetAttr(explicitHead, "tb_next"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(original, "tb_next"));
        object? token = PyErrors.EnterHandler(error);
        try { Assert.Same(error, PyErrors.Reraise()); }
        finally { PyErrors.LeaveHandler(token); }
        PyTraceback.PopTo(middle);
        PyTraceback.ReceiveException(error, receiver);
        Assert.Same(explicitHead, PyObject.GetAttr(Trace(error), "tb_next"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(original, "tb_next"));
    }

    [Fact]
    public void DeepReceiversDeduplicateIndependentlyOfWritableTail()
    {
        for (int i = 0; i < 6; i++) PyTraceback.PushFrame("deep.py", "layer" + i);
        var error = new PyValueError("deep");
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, 4);
        var inside = Trace(error);
        PyObject.SetAttr(inside, "tb_next", PyNone.Instance);
        // 中间catch再次接收时，已接收的三个内层激活都不能从去重历史中消失。
        PyTraceback.ReceiveException(error, 2);
        var head = Trace(error);
        var next = Assert.IsType<PyNativeTraceback>(PyObject.GetAttr(head, "tb_next"));
        Assert.Same(inside, PyObject.GetAttr(next, "tb_next"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(inside, "tb_next"));
    }

    [Fact]
    public void ColdTablesGrowWithRealStackAndPoppedSlotsGetNewActivation()
    {
        PyTraceback.PushFrame("grow.py", "warm");
        PyErrors.PrepareExplicitRaise(new PyValueError("warm"));
        PyTraceback.Reset();
        for (int i = 0; i < 260; i++) PyTraceback.PushFrame("grow.py", "layer");
        var error = new PyValueError("grow");
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, 1);
        var frames = new HashSet<object>(ReferenceEqualityComparer.Instance);
        object? node = Trace(error);
        while (node is PyNativeTraceback trace)
        {
            Assert.True(frames.Add(Frame(trace)));
            node = PyObject.GetAttr(trace, "tb_next");
        }
        Assert.Equal(260, frames.Count);
        PyTraceback.Reset();
        PyTraceback.PushFrame("grow.py", "layer");
        var later = new PyValueError("later");
        PyErrors.PrepareExplicitRaise(later);
        Assert.DoesNotContain(Frame(Trace(later)), frames);
    }
}

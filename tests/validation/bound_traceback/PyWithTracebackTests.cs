// 只使用实际传播产生的 traceback；拒绝同名或外来对象，不扩大 S2a 和 V1。
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyWithTracebackTests : IDisposable
{
    private readonly object? previous = PyErrors.EnterHandler(null);
    public PyWithTracebackTests() => PyTraceback.Reset();
    public void Dispose() { PyTraceback.Reset(); PyErrors.LeaveHandler(previous); }

    private static object Method(PyBaseException error) => PyObject.GetAttr(error, "with_traceback")!;
    private static object Call(object method, object? value) => PyOps.CallValue(method, [value], [], [])!;
#if !TRACE_ADAPTER_TEST
    private static PyNativeTraceback Seed(PyBaseException error, string function, int line)
    {
        var depth = PyTraceback.PushFrame("source.py", function);
        PyTraceback.SetLine(line);
        PyErrors.PrepareExplicitRaise(error);
        PyTraceback.ReceiveException(error, depth);
        PyOps.TracebackHandled(error);
        PyTraceback.PopTo(depth);
        return Assert.IsType<PyNativeTraceback>(PyErrors.ExceptionTraceback(error));
    }

    [Fact]
    public void ReplaceClearAndPrependPreserveSharedTailAndRemoveOldDisplay()
    {
        var source = new PyValueError("source");
        var tail = Seed(source, "other", 23);
        var target = new PyValueError("target");
        var old = Seed(target, "old", 8);
        var saved = Method(target);
        Assert.Same(target, PyObject.GetAttr(saved, "__self__"));
        Assert.Same(target, Call(saved, tail));
        Assert.Same(tail, PyErrors.ExceptionTraceback(target));
        Assert.Same(tail, PyErrors.ExceptionTraceback(source));
        Assert.DoesNotContain("in old", PyTraceback.FormatSingle(target));
        Assert.Contains("in other", PyTraceback.FormatSingle(target));
        var head = Seed(target, "new", 91);
        Assert.NotSame(head, tail);
        Assert.Same(tail, head.Next);
        Assert.Null(old.Next);
        Assert.Contains("in new", PyTraceback.FormatSingle(target));
        Assert.Contains("in other", PyTraceback.FormatSingle(target));
        Assert.Same(target, Call(saved, PyNone.Instance));
        Assert.Same(PyNone.Instance, PyErrors.ExceptionTraceback(target));
        Assert.Empty(target.Frames);
        Assert.Null(Seed(target, "after", 96).Next);
        Assert.Same(tail, head.Next);
        Assert.DoesNotContain("in other", PyTraceback.FormatSingle(target));
    }

    [Fact]
    public void InvalidAndForeignNeverReadUserFieldsOrReplaceChain()
    {
        var error = new PyValueError("x");
        var head = Seed(error, "real", 12);
        var method = Method(error);
        object[] invalid = [false, 1L, "traceback", new PyInstance(new PyClass("traceback")),
            new PyForeignModuleStateTests.ForeignModule(), head.Frame, error.Frames[0]];
        foreach (var value in invalid)
        {
            var bad = Assert.Throws<PyTypeError>(() => Call(method, value));
            Assert.Equal("__traceback__ must be a traceback or None", bad.Message);
            Assert.Same(head, PyErrors.ExceptionTraceback(error));
        }
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [null, null], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(method, [], ["tb"], [PyNone.Instance]));
        Assert.Same(head, PyErrors.ExceptionTraceback(error));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(error, "__traceback__", PyNone.Instance));
        error.ForeignObject = new PyForeignModuleStateTests.ForeignModule();
        Assert.Throws<PyNotImplementedError>(() => Call(method, PyNone.Instance));
        Assert.Same(head, error.NativeTraceback!.Head);
    }

    [Fact]
    public void BoundMethodDoesNotRedispatchAfterClassOrInstanceRebinding()
    {
        var cls = new PyClass("Child");
        var target = new PyValueError("child");
        target.BindPythonClass(cls);
        var method = Method(target);
        var sentinel = new object();
        PyObject.SetAttr(target, "with_traceback", sentinel);
        Assert.Same(sentinel, Method(target));
        PyObject.DelAttr(target, "with_traceback");
        PyObject.SetAttr(cls, "with_traceback", sentinel);
        Assert.Same(sentinel, Method(target));
        Assert.Same(target, Call(method, null));
        Assert.Same(PyNone.Instance, PyErrors.ExceptionTraceback(target));
    }

    [Fact]
    public void DomainSwitchRejectsSavedMethodWithoutLegacyMutation()
    {
        var error = new PyValueError("x");
        var method = Method(error);
        var head = Seed(error, "retained", 8);
        PyTraceProduct.Enter(1);
        try
        {
            var rejected = Assert.Throws<InvalidOperationException>(() => Call(method, PyNone.Instance));
            Assert.Equal("trace V1 history has a single owner", rejected.Message);
            var fresh = new PyValueError("fresh");
            Assert.Throws<InvalidOperationException>(() => Call(Method(fresh), head));
            Assert.Null(fresh.NativeTraceback);
            Assert.Same(head, error.NativeTraceback!.Head);
        }
        finally { PyTraceProduct.Exit(); }
    }
#else
    [Fact]
    public void ActiveAndClosedScopeRejectSelectionWithoutTouchingOwnerHistory()
    {
        var error = new PyValueError("trace");
        var method = Method(error);
        using (PyTraceAdapter.EnterScope())
        {
            Assert.Throws<PyNotImplementedError>(() => Call(method, PyNone.Instance));
            Assert.Null(error.NativeTraceback);
            Assert.Null(error.TraceAdapterBinding);
            long depth = PyTraceback.PushFrame("probe", "caller");
            PyTraceAdapter.PrepareExplicit(error);
            PyTraceAdapter.Handle(error, depth);
        }
        var owner = error.TraceAdapterBinding!.Owner;
        var before = owner.Snapshot;
        Assert.Throws<PyNotImplementedError>(() => Call(method, PyNone.Instance));
        Assert.Same(before, owner.Snapshot);
        Assert.Null(error.NativeTraceback);
    }
#endif
}

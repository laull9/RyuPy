// 实际本机异常接收者的显式早捕获：默认身份路径、外国异常壳和错误上下文均受保护。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyExceptionEarlyCaptureTests
{
    private static PyBaseException UserError()
    {
        var factory = new PyExceptionFactory((cls, args) => new PyException(cls.Name, "", args));
        var cls = (PyClass)PyOps.MakeClass("LocalError", [PyType.Get("ValueError")], factory);
        return (PyBaseException)cls.Invoke(["original"], [], [])!;
    }

    [Fact]
    public void DefaultAndExplicitCaptureKeepTheirSeparateReceivers()
    {
        var foreign = new PyValueError("foreign shell") { ForeignObject = new PyForeignModuleStateTests.ForeignModule() };
        Assert.False(PyOps.RequiresEarlyMethodCapture(foreign));
        Assert.Same(foreign, PyOps.CaptureMethodTarget(foreign, "unknown"));
        var ordinary = new PyInstance(new PyClass("ValueError"));
        Assert.False(PyOps.RequiresEarlyMethodCapture(ordinary));
        Assert.Same(ordinary, PyOps.CaptureMethodTarget(ordinary, "unknown"));
        var error = new PyValueError("native");
#if NATIVE_EXCEPTION_EARLY_CAPTURE
        Assert.True(PyOps.RequiresEarlyMethodCapture(error));
        Assert.Same(error, PyObject.GetAttr(PyOps.CaptureMethodTarget(error, "add_note"), "__self__"));
#else
        Assert.False(PyOps.RequiresEarlyMethodCapture(error));
        Assert.Same(error, PyOps.CaptureMethodTarget(error, "unknown"));
#endif
    }

    [Fact]
    public void ReboundInstanceCallableUsesCapturedIdentityOnlyInExplicitBuild()
    {
        var error = UserError();
        var first = PyNativeFunctions.CreateVariadic("before", args => "before:" + args[0]);
        var second = PyNativeFunctions.CreateVariadic("after", args => "after:" + args[0]);
        PyObject.SetAttr(error, "invoke", first);
        bool early = PyOps.IsModule(error);
        object? target = PyOps.CaptureModuleTarget(error, "invoke");
        PyObject.SetAttr(error, "invoke", second);
#if NATIVE_EXCEPTION_EARLY_CAPTURE
        Assert.True(early);
        Assert.Same(first, target);
        Assert.Equal("before:9", PyPic.CallCapturedMethod1(3917, early, target, "invoke", 9L));
        Assert.Equal("after:9", PyPic.CallCapturedMethod1(3917, true, PyOps.CaptureModuleTarget(error,"invoke"), "invoke", 9L));
#else
        Assert.False(early);
        Assert.Same(error, target);
        Assert.Equal("after:9", PyPic.CallCapturedMethod1(3917, early, target, "invoke", 9L));
#endif
    }

#if NATIVE_EXCEPTION_EARLY_CAPTURE
    [Fact]
    public void MissingLookupFailsBeforeArgumentAndRetainsActualFrameAndContext()
    {
        var receiver = UserError();
        var outer = new PyValueError("active");
        object? previous = PyErrors.EnterHandler(outer);
        long depth = PyTraceback.PushFrame("exception_capture.py", "caller");
        int arguments = 0;
        try
        {
            PyTraceback.SetLine(24);
            var error = Assert.Throws<PyAttributeError>(() =>
            {
                object? target = PyOps.CaptureMethodTarget(receiver, "unknown");
                arguments++;
                PyOps.CallCapturedMethod(true, target, "unknown", [], [], []);
            });
            Assert.Equal(0, arguments);
            Assert.Same(outer, error.Context);
            Assert.Equal(new PyStackFrame("exception_capture.py", "caller", 24), error.Frames[0]);
        }
        finally { PyTraceback.PopTo(depth); PyErrors.LeaveHandler(previous); }
    }
#endif
}

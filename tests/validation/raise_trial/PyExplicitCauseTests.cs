// 显式异常链：表达式由编译器求值，类实例化与绑定由运行时完成。
using System.Collections.Generic;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyExplicitCauseTests
{
    private static PyClass LoggedClass(string name, List<string> calls, PyBaseException? failure = null) =>
        (PyClass)PyOps.MakeClass(name, [PyType.Get("ValueError")], new PyExceptionFactory((cls, args) =>
        {
            calls.Add(cls.Name);
            if (failure is not null) throw failure;
            return new PyException(cls.Name, "", args);
        }));

    [Fact]
    public void BothClassesConstructOnceLeftToRight()
    {
        var calls = new List<string>();
        var left = LoggedClass("Left", calls);
        var right = LoggedClass("Right", calls);
        var result = (PyBaseException)PyErrors.PrepareExplicitRaise(PyOps.WithCause(left, right));
        Assert.Equal(["Left", "Right"], calls);
        Assert.Same(left, result.PythonClass);
        Assert.Same(right, result.Cause!.PythonClass);
        Assert.True(result.SuppressContextFlag);
        Assert.Null(result.Cause.Context);
    }

    [Fact]
    public void CauseIdentitySuppressionAndActiveContextAreIndependent()
    {
        var active = new PyRuntimeError("active");
        var saved = PyErrors.EnterHandler(active);
        try
        {
            foreach (object? reason in new object?[] { null, PyNone.Instance, active, PyType.Get("TypeError") })
            {
                var target = new PyValueError("saved");
                Assert.Same(target, PyErrors.PrepareExplicitRaise(PyOps.WithCause(target, reason)));
                if (reason is PyType) Assert.IsType<PyTypeError>(target.Cause);
                else Assert.Same(reason is PyNone ? null : reason, target.Cause);
                Assert.True(target.SuppressContextFlag);
                Assert.Same(active, target.Context);
            }
        }
        finally { PyErrors.LeaveHandler(saved); }
    }

    [Fact]
    public void InvalidClassesAreNotCalledAndErrorsDoNotMutateSavedTarget()
    {
        var active = new PyRuntimeError("active");
        var saved = PyErrors.EnterHandler(active);
        try
        {
            var calls = new List<string>();
            var fake = LoggedClass("ValueError", calls);
            fake.BuiltinBase = null;
            var good = LoggedClass("Good", calls);
            foreach (object invalid in new object[] { fake, 17L, PyType.Get("int") })
            {
                var target = new PyValueError("untouched");
                var err = Assert.Throws<PyTypeError>(() => PyOps.WithCause(target, invalid));
                Assert.Equal("exception causes must derive from BaseException", err.Message);
                Assert.Same(active, err.Context);
                Assert.Null(target.Context);
                Assert.Null(target.Cause);
                Assert.False(target.SuppressContextFlag);
                Assert.Same(PyNone.Instance, PyErrors.ExceptionTraceback(target));
                var wrong = Assert.Throws<PyTypeError>(() => PyOps.WithCause(invalid, good));
                Assert.Equal("exceptions must derive from BaseException", wrong.Message);
                Assert.Same(active, wrong.Context);
                Assert.Empty(calls);
            }
        }
        finally { PyErrors.LeaveHandler(saved); }
    }

    [Fact]
    public void RequiredConstructorArgumentsAreNotReplacedWithEmptyMessages()
    {
        var active = new PyRuntimeError("active");
        var saved = PyErrors.EnterHandler(active);
        try
        {
            var target = new PyValueError("untouched");
            var err = Assert.Throws<PyTypeError>(() => PyOps.WithCause(target, PyType.Get("URLError")));
            Assert.Equal("URLError() requires one reason argument", err.Message);
            Assert.Same(active, err.Context);
            Assert.Null(target.Context);
            Assert.Null(target.Cause);
            Assert.False(target.SuppressContextFlag);
        }
        finally { PyErrors.LeaveHandler(saved); }
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void ConstructorFailureStopsAndRetainsExactError(bool leftFails)
    {
        var active = new PyRuntimeError("active");
        var saved = PyErrors.EnterHandler(active);
        try
        {
            var calls = new List<string>();
            var error = new PyValueError("marker");
            var left = LoggedClass("Left", calls, leftFails ? error : null);
            var right = LoggedClass("Right", calls, leftFails ? null : error);
            Assert.Same(error, Assert.Throws<PyValueError>(() => PyOps.WithCause(left, right)));
            Assert.Same(active, error.Context);
            Assert.Equal(leftFails ? new[] { "Left" } : ["Left", "Right"], calls);
        }
        finally { PyErrors.LeaveHandler(saved); }
    }
}

#nullable enable
// 普通异常根初始化器的常驻冷合同；真正生成CLR派生链由原始Python双CP/JIT/OneFile用例验证。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyExceptionInitializerTests
{
    private static object Root => PyOps.TypeObject("Exception");
    private static object BaseRoot => PyOps.TypeObject("BaseException");
    private static object? Call(object? target, params object?[] args) =>
        PyOps.CallValue(target, args, [], []);

    [Fact]
    public void RootAndBoundSlotsUseTrueOriginalReceiverAndArguments()
    {
        var cause = new PyValueError("cause");
        var context = new PyTypeError("context");
        var error = new PyException("Exception", "before") { Context = context };
        error.WithCause(cause);
        object trace = PyErrors.ExceptionTraceback(error);
        Call(PyObject.GetAttr(error, "add_note"), "annotation");
        object? notes = PyObject.GetAttr(error, "__notes__");

        object? root = PyObject.GetAttr(Root, "__init__");
        object? baseInit = PyObject.GetAttr(BaseRoot, "__init__");
        Assert.NotSame(root, baseInit);
        Assert.Same(root, PyOps.PrepareMethod(Root, "__init__"));
        Assert.Same(Root, PyObject.GetAttr(root, "__objclass__"));
        Assert.Same(BaseRoot, PyObject.GetAttr(baseInit, "__objclass__"));

        var old = Assert.IsType<PyTuple>(PyObject.GetAttr(error, "args"));
        Assert.Same(old, PyObject.GetAttr(error, "args"));
        var payload = new PyList([]);
        var bound = PyObject.GetAttr(error, "__init__");
        var repeated = PyObject.GetAttr(error, "__init__");
        Assert.NotSame(bound, repeated);
        Assert.True(PyHash.Equal(bound, repeated));
        Assert.Equal(PyHash.Of(bound), PyHash.Of(repeated));
        Assert.Same(error, PyObject.GetAttr(bound, "__self__"));
        Assert.Same(Root, PyObject.GetAttr(bound, "__objclass__"));
        Assert.Equal("Exception.__init__", PyObject.GetAttr(bound, "__qualname__"));
        Assert.Equal("method-wrapper", PyRepr.TypeName(bound));

        Assert.Same(PyNone.Instance, Call(bound, payload));
        Assert.Equal("before", Assert.Single(old.Items));
        var updated = Assert.IsType<PyTuple>(PyObject.GetAttr(error, "args"));
        Assert.Same(payload, Assert.Single(updated.Items));
        Assert.Same(updated, PyObject.GetAttr(error, "args"));
        Assert.NotSame(old, updated);
        payload.Append(9L);
        Assert.Equal("[9]", error.Message);
        Assert.Same(PyNone.Instance, Call(baseInit, error));
        Assert.Empty(error.Args);
        Assert.Same(payload, Assert.Single(updated.Items));
        Assert.Same(notes, PyObject.GetAttr(error, "__notes__"));
        Assert.Same(context, error.Context);
        Assert.Same(cause, error.Cause);
        Assert.Same(trace, PyErrors.ExceptionTraceback(error));
        Assert.True(error.SuppressContextFlag);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void LiveLayoutMarkersInvalidateCapturedExceptionRootAuthority(bool exported)
    {
        int constructs = 0;
        PyExceptionFactory factory = (actual, args) =>
        {
            constructs++;
            return new PyException(actual.Name, "", args);
        };
        var cls = Assert.IsType<PyClass>(PyOps.MakeClass("LocalFault", [Root], factory));
        var error = Assert.IsType<PyException>(Call(cls, "initial"));
        Assert.Same(cls, error.PythonClass);
        Assert.Equal(1, constructs);
        object? root = PyObject.GetAttr(Root, "__init__");
        object? captured = PyObject.GetAttr(error, "__init__");
        Call(captured, "certified");
        var function = PyNativeFunctions.Create("read", ["self"], [null], 1, args => args[0]);
        cls.SetAttr("read", function);
        var ordinaryBound = PyObject.GetAttr(error, "read");
        Assert.Same(error, PyObject.GetAttr(ordinaryBound, "__self__"));
        Assert.Same(function, PyObject.GetAttr(ordinaryBound, "__func__"));
        Assert.Equal("readonly attribute", Assert.Throws<PyAttributeError>(
            () => PyObject.SetAttr(ordinaryBound, "__self__", null)).PyMessage);
        var unrelated = new PyClass("LocalFault");
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(new PyBoundMethod(unrelated, error, function), "__self__"));
        var old = error.Args;

        // 真实本地Class字段变更后仍保存的旧wrapper不能保留已失效的native权限。
        if (exported) cls.FreezeExportedException();
        else cls.DataclassActive = true;
        Assert.Throws<PyNotImplementedError>(() => Call(root, error, "wrong"));
        Assert.Throws<PyNotImplementedError>(() => Call(captured, "wrong"));
        Assert.Throws<PyNotImplementedError>(() => Call(PyLexicalSuper.Type, cls, error));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(ordinaryBound, "__self__"));
        Assert.Same(old, error.Args);
        Assert.Equal("certified", Assert.Single(old));
        Assert.Equal(1, constructs);
    }

    [Fact]
    public void RejectsWrongOwnersForeignAndUnprovedLayoutsBeforeMutation()
    {
        object? init = PyObject.GetAttr(Root, "__init__");
        object? baseInit = PyObject.GetAttr(BaseRoot, "__init__");
        var baseError = new PyBaseException("BaseException", "base");
        var original = baseError.Args;
        Assert.Throws<PyTypeError>(() => Call(init, baseError, "wrong"));
        Assert.Same(original, baseError.Args);
        Assert.Throws<PyTypeError>(() => Call(init));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(init, [PyNone.Instance], ["x"], [1L]));
        Assert.Same(PyNone.Instance, Call(baseInit, baseError, 4L));
        Assert.Equal(4L, Assert.Single(baseError.Args));

        var impostor = new PyBaseException("Exception", "impostor");
        Assert.Throws<PyNotImplementedError>(() => Call(baseInit, impostor, "wrong"));
        var special = new PyValueError("special");
        Assert.Throws<PyNotImplementedError>(() => Call(baseInit, special, "wrong"));
        Assert.Equal("special", special.Message);
        var native = new PyException("Exception", "native");
        var before = native.Args;
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(init, [native], ["x"], [1L]));
        Assert.Same(before, native.Args);
        native.ForeignObject = new PyForeignModuleStateTests.ForeignModule();
        Assert.Throws<PyNotImplementedError>(() => Call(init, native, "wrong"));
        Assert.Same(before, native.Args);
    }
}

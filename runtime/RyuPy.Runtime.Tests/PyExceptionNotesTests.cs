// 原生异常 note 的常驻运行时契约：字段使用真实对象，不改传播及父链。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyExceptionNotesTests
{
    private static object? Call(object? target, params object?[] args) => PyOps.CallValue(target, args, [], []);

    [Fact]
    public void NotesPreserveOriginalExceptionAndLiveListAcrossBoundAndRootCalls()
    {
        var cause = new PyKeyError("cause");
        var context = new PyValueError("context");
        var error = new PyRuntimeError("original") { Context = context };
        error.WithCause(cause);
        object trace = PyErrors.ExceptionTraceback(error);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(error, "__notes__"));
        object? bound = PyObject.GetAttr(error, "add_note");
        Assert.Same(error, PyObject.GetAttr(bound, "__self__"));
        Assert.Same(PyNone.Instance, Call(bound, "a"));
        var list = Assert.IsType<PyList>(PyObject.GetAttr(error, "__notes__"));
        object? root = PyObject.GetAttr(PyType.Get("BaseException"), "add_note");
        Assert.Same(root, PyObject.GetAttr(PyType.Get("RuntimeError"), "add_note"));
        Assert.Same(PyType.Get("BaseException"), PyObject.GetAttr(root, "__objclass__"));
        Assert.Same(PyNone.Instance, Call(root, error, "a"));
        Assert.Same(list, PyObject.GetAttr(error, "__notes__"));
        Assert.Equal(new object?[] { "a", "a" }, list.Items);
        Assert.Same(cause, error.Cause);
        Assert.Same(context, error.Context);
        Assert.True(error.SuppressContextFlag);
        Assert.Same(trace, PyErrors.ExceptionTraceback(error));
        PyObject.DelAttr(error, "__notes__");
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(error, "__notes__"));
        Call(bound, "new");
        Assert.NotSame(list, PyObject.GetAttr(error, "__notes__"));
        Assert.Equal(2, list.Count);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("bad")]
    [InlineData(42)]
    public void RejectInvalidNoteBeforeMutatingInvalidStorage(object? value)
    {
        var error = new PyValueError("unchanged");
        PyObject.SetAttr(error, "__notes__", value);
        var bound = PyObject.GetAttr(error, "add_note");
        Assert.Contains("note must be a str", Assert.Throws<PyTypeError>(() => Call(bound, 12L)).PyMessage);
        Assert.Equal("Cannot add note: __notes__ is not a list",
            Assert.Throws<PyTypeError>(() => Call(bound, "valid")).PyMessage);
        Assert.Same(value, PyObject.GetAttr(error, "__notes__"));
        Assert.Equal("unchanged", error.PyMessage);
    }

    [Fact]
    public void FailedArityDoesNotCreateNotesAndReceiverMustBeRealException()
    {
        var error = new PyValueError("original");
        var bound = PyObject.GetAttr(error, "add_note");
        var root = PyObject.GetAttr(PyType.Get("BaseException"), "add_note");
        Assert.Equal("ValueError.add_note() takes exactly one argument (0 given)",
            Assert.Throws<PyTypeError>(() => Call(bound)).PyMessage);
        Assert.Equal("ValueError.add_note() takes no keyword arguments",
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(bound, [], ["note"], ["value"])).PyMessage);
        Assert.Equal("BaseException.add_note() takes exactly one argument (0 given)",
            Assert.Throws<PyTypeError>(() => Call(root, error)).PyMessage);
        Assert.Contains("doesn't apply", Assert.Throws<PyTypeError>(() => Call(root, 1L, "note")).PyMessage);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(error, "__notes__"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(PyType.Get("str"), "add_note"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(new PyClass("BaseException"), "add_note"));
    }

    [Fact]
    public void NativeExactExceptionMethodShadowAndDeleteAreInstanceLocal()
    {
        var a = new PyValueError("a");
        var b = new PyValueError("b");
        var stored = PyObject.GetAttr(a, "add_note");
        PyObject.SetAttr(a, "add_note", "shadow");
        Assert.Equal("shadow", PyObject.GetAttr(a, "add_note"));
        Assert.IsType<PyBuiltinMethod>(PyObject.GetAttr(b, "add_note"));
        Call(stored, "captured");
        PyObject.DelAttr(a, "add_note");
        Assert.IsType<PyBuiltinMethod>(PyObject.GetAttr(a, "add_note"));
        Assert.Throws<PyAttributeError>(() => PyObject.DelAttr(a, "add_note"));
        Assert.Equal("captured", Assert.IsType<PyList>(PyObject.GetAttr(a, "__notes__")).GetItem(0L));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(b, "__notes__"));
    }
}

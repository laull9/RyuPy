#nullable enable
// ValueError 根初始化器只接受真实原生布局；测试保存描述符、普通调用及失败原子性。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyValueErrorInitializerTests
{
    private static object Root => PyOps.TypeObject("ValueError");

    [Fact]
    public void SameDescriptorReplacesOnlyArgumentsWithoutEagerFormatting()
    {
        var init = PyObject.GetAttr(Root, "__init__");
        Assert.Same(init, PyOps.PrepareMethod(Root, "__init__"));
        Assert.Same(Root, PyObject.GetAttr(init, "__objclass__"));
        var cause = new PyTypeError("cause");
        var error = new PyValueError("before") { Context = cause };
        error.WithCause(cause);
        var old = Assert.IsType<PyTuple>(PyObject.GetAttr(error, "args"));
        var list = new PyList([]);
        object?[] args = [error, list];
        Assert.Same(PyNone.Instance, PyOps.CallValue(init, args, [], []));
        args[1] = null;
        Assert.Same(list, Assert.Single(error.Args));
        Assert.Equal("before", Assert.Single(old.Items));
        var current = PyObject.GetAttr(error, "args");
        Assert.NotSame(old, current);
        Assert.Same(current, PyObject.GetAttr(error, "args"));
        list.Append(9L);
        Assert.Equal("[9]", error.Message);
        Assert.Equal("ValueError([9])", PyRepr.Repr(error));
        Assert.Same(PyNone.Instance, PyOps.CallMethod(Root, "__init__", [error], [], []));
        Assert.Empty(error.Args);
        Assert.Equal("", error.Message);
        Assert.Same(cause, error.Context);
        Assert.Same(cause, error.Cause);
        Assert.True(error.SuppressContextFlag);
    }

    [Fact]
    public void RejectsForgedNameAndKeywordBeforeMutatingArguments()
    {
        var impostor = new PyBaseException("ValueError", "not real");
        Assert.Throws<PyTypeError>(() => PyOps.CallMethod(Root, "__init__", [impostor], [], []));
        Assert.Equal("not real", impostor.Message);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(PyOps.TypeObject("TypeError"), "__init__"));
        var error = new PyValueError("before");
        var before = error.Args;
        Assert.Throws<PyTypeError>(() => PyOps.CallMethod(Root, "__init__", [error, 1L], ["x"], [2L]));
        Assert.Same(before, error.Args);
        Assert.Equal("before", error.Message);
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallMethod(Root, "__init__", [new PyUnsupportedOperation()], [], []));
    }

    [Fact]
    public void NativeSubclassKeepsSpecialFieldsAndOrdinaryExceptionFactoryRemainsEager()
    {
        var error = new PyJSONDecodeError("bad", "xyz", 1);
        PyOps.CallMethod(Root, "__init__", [error, "updated"], [], []);
        Assert.Equal("updated", error.Message);
        Assert.Equal("bad", error.Msg);
        Assert.Equal(1L, error.Pos);
        Assert.Equal("ordinary", PyErrors.UserExceptionMessageForBase("TypeError", ["ordinary"]));
        Assert.Equal("", PyErrors.UserExceptionMessageForBase("ValueError", ["lazy"]));
    }
}

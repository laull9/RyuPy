// 类钩子只从当前 MRO 解析，PIC 不能让第二次及后续写绕过用户代码。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyOrdinarySetAttrTests
{
    [Fact]
    public void LiveClassHookControlsBuiltinAndRepeatedWrites()
    {
        var root = new PyClass("Root");
        PyOps.FinalizeOrdinaryClass(root);
        var child = new PyClass("Child") { BaseClass = root };
        PyOps.FinalizeOrdinaryClass(child);
        var value = new PyInstance(child);
        var direct = PyObject.GetAttr(PyOps.TypeObject("object"), "__setattr__");
        var calls = new List<long>();
        var error = new PyValueError("blocked");
        var hook = PyNativeFunctions.CreateVariadic("custom", args =>
        {
            Assert.Same(value, args[0]);
            long current = Assert.IsType<long>(args[2]);
            calls.Add(current);
            if (current < 0) throw error;
            PyOps.CallValue(direct, [value, args[1], current + 1], [], []);
            return false;
        });
        PyObject.SetAttr(value, "__setattr__", PyNone.Instance);
        void Write(long n) => PyPic.SetAttr(51, value, "x", n);
        Write(1); Write(2);
        root.SetAttr("__setattr__", hook);
        Write(3); Write(4);
        Assert.Equal(5L, PyObject.GetAttr(value, "x"));
        Assert.Same(error, Assert.Throws<PyValueError>(() =>
            PyOps.CallBuiltin("setattr", [value, "x", -1L], [], [])));
        Assert.Equal(5L, PyObject.GetAttr(value, "x"));
        PyObject.DelAttr(root, "__setattr__");
        Write(8);
        Assert.Equal(8L, PyObject.GetAttr(value, "x"));
        Assert.Equal(new long[] { 3, 4, -1 }, calls);
    }

    [Fact]
    public void UnknownHookCannotFallThroughToStorage()
    {
        var type = new PyClass("Reject");
        PyOps.FinalizeOrdinaryClass(type);
        var value = new PyInstance(type);
        PyObject.SetAttr(value, "x", 1L);
        type.SetAttr("__setattr__", PyNone.Instance);
        var error = Assert.Throws<PyTypeError>(() => PyObject.SetAttr(value, "x", 2L));
        Assert.Equal("'NoneType' object is not callable", error.Message);
        type.SetAttr("__setattr__", new PyInstance(new PyClass("UnknownDescriptor")));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(value, "x", 2L));
        Assert.Equal(1L, PyObject.GetAttr(value, "x"));
    }

    [Fact]
    public void NativeLayoutKeepsItsOriginalAssignmentPath()
    {
        var type = new PyClass("Special");
        type.SetAttr("__setattr__", PyNone.Instance);
        PyOps.FinalizeOrdinaryClass(type);
        type.IsNativeRuntimeClass = true;
        var value = new PyInstance(type);
        PyObject.SetAttr(value, "x", 2L);
        PyPic.SetAttr(53, value, "x", 3L);
        Assert.Equal(3L, PyObject.GetAttr(value, "x"));
    }
}

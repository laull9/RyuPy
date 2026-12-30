// 连接异常仅增加已登记原生内建族；不迁移errno、用户派生或异常传播。
using System;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyConnectionExceptionTests
{
    private static readonly (string Name, Type Clr)[] Family =
    [
        ("ConnectionError", typeof(PyConnectionError)),
        ("BrokenPipeError", typeof(PyBrokenPipeError)),
        ("ConnectionAbortedError", typeof(PyConnectionAbortedError)),
        ("ConnectionRefusedError", typeof(PyConnectionRefusedError)),
        ("ConnectionResetError", typeof(PyConnectionResetError)),
    ];

    [Fact]
    public void RegisteredFactoriesUseTheActualClrFamilyAndSharedBuiltinObjects()
    {
        foreach (var (name, clr) in Family)
        {
            object type = PyOps.TypeObject(name);
            Assert.Same(type, PyModuleBuiltins.Default.Get(name));
            Assert.False(PyModuleBuiltins.IsUnsupported(name));
            Assert.True(PyExceptionTypes.IsKnown(name));
            Assert.True(PyExceptionHierarchy.IsKnown(name));
            Assert.Equal(name == "ConnectionError" ? typeof(PyOSError) : typeof(PyConnectionError), clr.BaseType);
            var factoryError = PyExceptionTypes.Create(name, "failure");
            Assert.Equal(clr, factoryError.GetType());
            Assert.Equal(name, factoryError.PyTypeName);
            Assert.Same(type, PyObject.TypeOf(factoryError));

            object marker = new object();
            foreach (object arg in new object[] { marker, PyNone.Instance, "closed" })
            {
                var actual = Assert.IsAssignableFrom<PyConnectionError>(PyOps.CallValue(type, [arg], [], []));
                Assert.Equal(clr, actual.GetType());
                Assert.Same(type, PyObject.TypeOf(actual));
                Assert.Same(arg, Assert.Single(actual.Args));
            }

            var empty = Assert.IsAssignableFrom<PyConnectionError>(PyOps.CallValue(type, [], [], []));
            Assert.Equal(clr, empty.GetType());
            Assert.Empty(empty.Args);
            Assert.Equal("", PyRepr.Str(empty));
            Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(type, [32L, "closed"], [], []));
            Assert.Throws<PyTypeError>(() => PyOps.CallValue(type, [], ["message"], ["bad"]));
            Assert.Throws<PyTypeError>(() => PyOps.MakeClass("User", [type], null));
            Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(type));
        }
    }

    [Fact]
    public void DynamicTargetsUseTheRealFamilyAndNeverANameOnlyForgery()
    {
        foreach (var (name, _) in Family)
        {
            var actual = PyExceptionTypes.Create(name, "");
            foreach (var (target, _) in Family)
            {
                bool expected = target == "ConnectionError" || target == name;
                Assert.Equal(expected, PyErrors.MatchDynamicException(actual, PyType.Get(target)));
                Assert.Equal(expected, PyExceptionHierarchy.IsSubclass(name, target));
            }
            foreach (string parent in new[] { "OSError", "Exception", "BaseException" })
                Assert.True(PyErrors.MatchDynamicException(actual, PyType.Get(parent)));
            foreach (string sibling in new[] { "TimeoutError", "FileNotFoundError", "ValueError" })
                Assert.False(PyErrors.MatchDynamicException(actual, PyType.Get(sibling)));

            var forged = new PyException(name, "display only");
            Assert.False(PyErrors.MatchDynamicException(forged, PyType.Get(name)));
            Assert.False(PyErrors.MatchDynamicException(forged, PyType.Get("ConnectionError")));
            Assert.Throws<PyTypeError>(() => PyErrors.MatchDynamicException(actual, new PyClass(name)));
            Assert.Throws<PyTypeError>(() => PyErrors.MatchDynamicException(actual,
                new PyTuple([PyType.Get(name), PyType.Get("int")])));
        }
        var leaves = new PyTuple([PyType.Get("BrokenPipeError"), PyType.Get("ConnectionAbortedError"),
            PyType.Get("ConnectionResetError")]);
        Assert.True(PyErrors.MatchDynamicException(new PyBrokenPipeError("closed"), leaves));
        Assert.True(PyErrors.MatchDynamicException(new PyConnectionAbortedError("closed"), leaves));
        Assert.True(PyErrors.MatchDynamicException(new PyConnectionResetError("closed"), leaves));
        Assert.False(PyErrors.MatchDynamicException(new PyConnectionRefusedError("closed"), leaves));
        Assert.False(PyErrors.MatchDynamicException(new PyConnectionError("closed"), leaves));
        Assert.False(PyErrors.MatchDynamicException(new PyOSError("closed"), leaves));
        Assert.False(PyErrors.MatchDynamicException(new PyFileNotFoundError("missing"), leaves));
    }
}

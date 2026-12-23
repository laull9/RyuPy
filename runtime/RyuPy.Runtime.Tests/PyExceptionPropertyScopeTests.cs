// 白盒仅验证实际来源/receiver guard与对象身份；真实Python签名及PE由独立端到端门证明。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyExceptionPropertyScopeTests
{
    private static PyClass Class(string name, PyClass? parent = null)
    {
        PyExceptionFactory factory = (_, _) => new PyValueError("original");
        return (PyClass)PyOps.MakeClass(name, [parent is null ? PyType.Get("ValueError") : parent], factory);
    }

    private static PySignature Signature(string name, bool setter = false, bool registered = true)
    {
        var sig = setter ? PySignature.Create(name, ["self", "value"], ["pos", "pos"], ["0", "0"])
            : PySignature.Create(name, ["self"], ["pos"], ["0"]);
        if (registered)
        {
            object source = PyTraceback.CreateLegacyCodeSourceV1("unit", "unit.py", _ => throw new PyAttributeError("missing"));
            PyOps.FunctionDefinitionWithSource(sig, name, 1, source);
        }
        return sig;
    }

    private static PyFunction Function(string name, PyCall body, bool setter = false, bool registered = true) =>
        new(name, Signature(name, setter, registered), body, [], usesSuper: false);

    private static object? Read(PyFunction fn, object?[] args, string[] names, object?[] values) =>
        ((PyBaseException)args[0]!).UserAttributes["payload"];

    private static object? Identity(PyFunction fn, object?[] args, string[] names, object?[] values) => args[0];

    private static object? Write(PyFunction fn, object?[] args, string[] names, object?[] values)
    {
        ((PyBaseException)args[0]!).UserAttributes["payload"] = args[1];
        return PyNone.Instance;
    }

    private static object? Remove(PyFunction fn, object?[] args, string[] names, object?[] values)
    {
        ((PyBaseException)args[0]!).UserAttributes["payload"] = "deleted";
        return PyNone.Instance;
    }

    [Fact]
    public void ActualNativeExceptionAndInheritedOwnerUseRealAccessorsWithoutOverwritingShadowStorage()
    {
        var root = Class("Root");
        var child = Class("Child", root);
        var error = Assert.IsType<PyValueError>(child.Invoke([], [], []));
        Assert.Same(child, error.PythonClass);
        error.UserAttributes["payload"] = 17L;
        error.UserAttributes["field"] = "old";
        var getter = Function("read", Read);
        Assert.True(PyFunctionDefinition.IsOrdinarySourceDefinition(getter.Signature));
        Assert.Null(getter.Body.Target);
        var property = new PyProperty(getter, Function("write", Write, setter: true), Function("remove", Remove));
        root.SetAttr("field", property);
        root.SetAttr("identity", new PyProperty(Function("identity", Identity)));
        Assert.Same(property, PyObject.GetAttr(child, "field"));
        Assert.Same(error, PyObject.GetAttr(error, "identity"));
        Assert.Equal(17L, PyObject.GetAttr(error, "field"));
        PyObject.SetAttr(error, "field", 43L);
        Assert.Equal(43L, PyObject.GetAttr(error, "field"));
        Assert.Equal("old", error.UserAttributes["field"]);
        PyObject.DelAttr(error, "field");
        Assert.Equal("deleted", PyObject.GetAttr(error, "field"));
        Assert.Equal("old", error.UserAttributes["field"]);
        PyObject.DelAttr(root, "field");
        Assert.Equal("old", PyObject.GetAttr(error, "field"));
    }

    [Fact]
    public void UnregisteredAndForeignCallableShapesNeverAcquirePropertyAuthority()
    {
        var cls = Class("Local");
        var error = Assert.IsType<PyValueError>(cls.Invoke([], [], []));
        error.UserAttributes["payload"] = 42L;
        cls.SetAttr("item", new PyProperty(Function("unregistered", Read, registered: false)));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(error, "item"));
        int called = 0;
        var capture = Function("capture", (_, _, _, _) => { called++; return 99L; });
        Assert.NotNull(capture.Body.Target);
        cls.SetAttr("item", new PyProperty(capture));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(error, "item"));
        Assert.Equal(0, called);
        cls.SetAttr("item", new PyProperty(Function("read", Read)));
        error.UserAttributes["item"] = "original";
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(error, "item", "bad"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.DelAttr(error, "item"));
        Assert.Equal("original", error.UserAttributes["item"]);
        Assert.Equal(42L, PyObject.GetAttr(error, "item"));
        cls.SetAttr("__notes__", new PyProperty(Function("note", Identity)));
        cls.SetAttr("__traceback__", new PyProperty(Function("trace", Identity)));
        Assert.Contains("native exception notes", Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(error, "__notes__")).PyMessage);
        Assert.Contains("native exception traceback overrides", Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(error, "__traceback__")).PyMessage);
    }

    [Fact]
    public void ActualExceptionCarrierAloneCannotAuthorizeWrongClassOrCustomAttributeHooks()
    {
        var fake = new PyClass("NotException");
        var impostor = new PyValueError("original");
        impostor.BindPythonClass(fake);
        var property = new PyProperty(Function("identity", Identity), Function("write", Write, setter: true));
        fake.SetAttr("field", property);
        Assert.Same(property, PyObject.GetAttr(impostor, "field"));
        var actual = Class("Hooked");
        var error = Assert.IsType<PyValueError>(actual.Invoke([], [], []));
        actual.SetAttr("field", property);
        actual.SetAttr("__getattr__", Function("hook", Identity));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(error, "field"));
        PyObject.DelAttr(actual, "__getattr__");
        actual.SetAttr("__setattr__", Function("hook2", Identity));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(error, "field", "bad"));
        Assert.False(error.UserAttributes.ContainsKey("payload"));
    }
}

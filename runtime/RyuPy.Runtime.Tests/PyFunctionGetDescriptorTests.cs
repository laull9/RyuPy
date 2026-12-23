// 实际编译来源、非数据遮蔽、明确词法边界，以及显式绑定消费真实函数与接收者。
namespace RyuPy.Runtime.Tests;

public sealed class PyFunctionGetDescriptorTests
{
    private static PyFunction Function(bool certified = true, bool super = false)
    {
        var signature = PySignature.Create("real", ["self"], ["pos"], ["0"]);
        if (certified)
            PyOps.FunctionDefinitionWithSource(signature, "real", 1,
                PyTraceback.CreateLegacyCodeSourceV1("ordinary", "ordinary.py", static _ => null));
        return new PyFunction("real", signature, ReturnFirst, [null], super);
    }

    private static object? ReturnFirst(PyFunction self, object?[] args, string[] names, object?[] values) => args[0];

    [Fact]
    public void ExplicitGetKeepsTrueFunctionAndReceiverAndNondataShadow()
    {
        var f=Function();
        var first=PyObject.GetAttr(f,"__get__");
        var second=PyObject.GetAttr(f,"__get__");
        Assert.NotSame(first,second);
        Assert.True(PyHash.Equal(first,second));
        Assert.Equal(PyHash.Of(first),PyHash.Of(second));
        Assert.Same(f,PyObject.GetAttr(first,"__self__"));
        Assert.Same(PyType.Get("method-wrapper"),PyObject.TypeOf(first));
        Assert.Same(PyType.Get("function"),PyObject.GetAttr(first,"__objclass__"));
        object target=new PyList();
        object bound=PyOps.CallValue(first,[target,0L],[],[])!;
        Assert.Same(PyType.Get("method"),PyObject.TypeOf(bound));
        Assert.Same(target,PyObject.GetAttr(bound,"__self__"));
        Assert.Same(f,PyObject.GetAttr(bound,"__func__"));
        Assert.Same(target,PyOps.CallValue(bound,[],[],[]));
        Assert.Same(f,PyOps.CallValue(first,[PyNone.Instance,0L],[],[]));
        Assert.Equal("__get__(None, None) is invalid",
            Assert.Throws<PyTypeError>(()=>PyOps.CallValue(first,[PyNone.Instance],[],[])).Message);
        Assert.Equal("readonly attribute",Assert.Throws<PyAttributeError>(()=>PyObject.SetAttr(first,"__self__",target)).Message);
        PyObject.SetAttr(f,"__get__","own");
        Assert.Equal("own",PyObject.GetAttr(f,"__get__"));
        Assert.Same(target,PyOps.CallValue(bound,[],[],[]));
        PyObject.DelAttr(f,"__get__");
        Assert.True(PyHash.Equal(first,PyObject.GetAttr(f,"__get__")));
        Assert.Throws<PyAttributeError>(()=>PyObject.GetAttr(Function(false),"__get__"));
    }

    [Fact]
    public void ExplicitGetCannotInventALexicalSuperOwner()
    {
        var f=Function(super:true);
        var get=PyObject.GetAttr(f,"__get__");
        Assert.Same(f,PyOps.CallValue(get,[PyNone.Instance,0L],[],[]));
        Assert.Throws<PyNotImplementedError>(()=>PyOps.CallValue(get,[0L],[],[]));
        var foreign=new PyForeignModuleStateTests.ForeignModule();
        Assert.Throws<PyNotImplementedError>(()=>PyOps.CallValue(PyObject.GetAttr(Function(),"__get__"),[foreign],[],[]));
    }
}

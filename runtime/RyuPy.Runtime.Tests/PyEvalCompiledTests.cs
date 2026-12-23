#if NATIVE_COMPILE_UNITS
// 不修改进程默认内建表。对同一编译器签发的代码复用身份，变化的是每次显式传入的环境。
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
public class PyEvalCompiledTests
{
    [Fact]
    public void ExplicitNamespacesObserveReboundBuiltinsAndKeepLocalsSeparate()
    {
        static void Body(object c) => PyExecUnits.StoreTop(c, "output", PyExecUnits.LoadTop(c, "token"));
        const string token = "eval-test-rebind-dictionary";
        PyExecUnits.RegisterNamed(token, "eval-test.py", Body);
        var code = Assert.IsType<PyCompiledExecObject>(PyCompiledExecObject.Compile("@compile-unit",
            [token, PyOps.BuiltinFunction("compile"), "output=token", "eval-test.py", "exec"]));
        var g=new PyDict(); var l=new PyDict(); var first=new PyDict(); var second=new PyDict();
        first.Set("token",11L); second.Set("token",81L);
        g.Set("__builtins__",first); Assert.Same(PyNone.Instance,code.EvaluateNamespaces(g,l));
        Assert.True(l.TryGet("output",out var a)); Assert.Equal(11L,a); Assert.False(g.TryGet("output",out _));
        g.Set("__builtins__",second); Assert.Same(PyNone.Instance,code.EvaluateNamespaces(g,g));
        Assert.True(g.TryGet("output",out var b)); Assert.Equal(81L,b);
        var unknown=new PyDict(); Assert.Throws<PyNotImplementedError>(()=>code.EvaluateNamespaces(unknown,l));
        Assert.False(unknown.TryGet("__builtins__",out _)); Assert.True(l.TryGet("output",out var still)); Assert.Equal(11L,still);
    }
}
#endif

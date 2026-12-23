#if NATIVE_COMPILE_UNITS
// 原生结果架必须与本次实际执行 context 同生共亡；递归、失败和返回对象均不能串架。
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
public class PyExecExpressionTests
{
    [Fact]
    public void ResultsArePrivatePerExecutionAndModeIsAuthentic()
    {
        PyCompiledExecObject? code=null;
        object? expired=null;
        var g=new PyDict();g.Set("__builtins__",new PyDict());
        var outer=new PyDict();var inner=new PyDict();
        inner.Set("depth",2L);outer.Set("depth",1L);
        void Body(object context){
            expired=context;
            long depth=(long)PyExecUnits.LoadTop(context,"depth")!;
            if(depth==1){
                Assert.Equal(2L,code!.EvaluateNamespaces(g,inner));
                PyExecUnits.SetExpressionResult(context,11L);
            }else if(depth==9)throw new PyNameError("failure");
            else PyExecUnits.SetExpressionResult(context,depth);
        }
        const string token="eval-expression-private-result";
        const string file="expression-test.py";
        PyExecUnits.RegisterExpression(token,file,Body);
        Assert.Throws<PyNotImplementedError>(()=>PyExecUnits.RegisterNamed(token,file,Body));
        Assert.Throws<PyRuntimeError>(()=>PyExecUnits.Lookup(token,file));
        code=Assert.IsType<PyCompiledExecObject>(PyCompiledExecObject.Compile("@compile-unit",
            [token,PyOps.BuiltinFunction("compile"),"depth",file,"eval"]));
        Assert.Equal(11L,code.EvaluateNamespaces(g,outer));
        Assert.False(g.TryGet("result",out _));Assert.False(outer.TryGet("result",out _));
        Assert.Throws<PyRuntimeError>(()=>PyExecUnits.SetExpressionResult(expired,77L));
        Assert.Same(PyNone.Instance,code.Execute([code,g,outer],[]));
        inner.Set("depth",9L);
        Assert.Throws<PyNameError>(()=>code.EvaluateNamespaces(g,inner));
        Assert.Throws<PyRuntimeError>(()=>PyExecUnits.SetExpressionResult(expired,77L));
        inner.Set("depth",2L);Assert.Equal(2L,code.EvaluateNamespaces(g,inner));
    }
}
#endif

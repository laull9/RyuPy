#if NATIVE_EXEC_UNITS
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

public class PyExecConstantsTests
{
    [Fact]
    public void ReusableCodeOwnerAndExecutionDictionariesAreOrthogonal()
    {
        var code=new PyExecConstants();var builtin=new PyDict();var g1=new PyDict(); var g2=new PyDict();
        var ctx1=new PyModuleExecutionContext(PyModuleInstanceState.ForExec(g1,code),builtin);
        var ctx2=new PyModuleExecutionContext(PyModuleInstanceState.ForExec(g2,code),builtin);
        var fresh=new PyModuleExecutionContext(PyModuleInstanceState.ForExec(g1,new()),builtin);
        g1.Set("n",3L);g2.Set("n",7L);
        Assert.Equal(3L,PyModuleInstances.LoadName(ctx1,"n"));Assert.Equal(7L,PyModuleInstances.LoadName(ctx2,"n"));
        foreach(object value in new object[]{1000L,3.125,"not interned!"}){
            var held=PyExecUnits.OwnedConstant(ctx1,value);
            Assert.NotSame(value,held);Assert.Same(held,PyExecUnits.OwnedConstant(ctx2,value));
            Assert.NotSame(held,PyExecUnits.OwnedConstant(fresh,value));
        }
        Assert.NotSame(code.Load(1L),code.Load(1.0));Assert.NotSame(code.Load(0.0),code.Load(-0.0));
        Assert.NotSame(code.Load(new PyTuple([1L])),code.Load(new PyTuple([true])));
        Assert.Same(code.Load(new PyTuple([1L,2L])),code.Load(new PyTuple([1L,2L])));
        Assert.Throws<PyNotImplementedError>(()=>code.Load(new PyList()));
        Assert.Throws<PyRuntimeError>(()=>PyExecUnits.OwnedConstant(new object(),1234L));
    }
}
#endif

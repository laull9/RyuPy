#if NATIVE_EXEC_UNITS
// 单元顶层局部映射不泄漏到函数 owner，替代 callable 不触发正文。实际编译单元另有 JIT/AOT 验收。
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
public class PyExecUnitsTests
{
    [Fact]
    public void SeparateTopLocalsAndStableOwner()
    {
        var g=new PyDict();var l=new PyDict();g.Set("k",3L);l.Set("k",7L);
        object? saved=null;
        void Body(object ctx){saved=ctx;Assert.Equal(7L,PyExecUnits.LoadTop(ctx,"k"));
            Assert.Equal(3L,PyModuleInstances.LoadName(ctx,"k"));PyExecUnits.StoreTop(ctx,"x",5L);}
        PyExecUnits.Register("test-owner",Body);
        Assert.Same(PyNone.Instance,PyOps.CallBuiltin("@exec-unit",["test-owner",PyOps.BuiltinFunction("exec"),"x=5",g,l],[],[]));
        Assert.True(l.TryGet("x",out var x)); Assert.Equal(5L,x); Assert.False(g.TryGet("x",out _));
        g.Set("k",11L);Assert.Equal(11L,PyModuleInstances.LoadName(saved!,"k"));
        Assert.Throws<PyRuntimeError>(()=>PyExecUnits.LoadTop(saved!,"k"));
    }
}
#endif

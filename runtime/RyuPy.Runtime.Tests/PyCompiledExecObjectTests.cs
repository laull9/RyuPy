#if NATIVE_COMPILE_UNITS
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

public class PyCompiledExecObjectTests
{
    [Fact]
    public void OnlyActualExecutionFrameRetainsTopCodeAfterFailure()
    {
        PyModuleExecutionContext? holder=null;ModuleExecutionSource? captured=null;
        var source=PyTraceback.CreateCodeSource("test","frames.py",null);
        void Body(object ctx){
            holder=(PyModuleExecutionContext)ctx;
            captured=(ModuleExecutionSource)PyTraceback.CreateModuleExecutionSourceWithCode(source,ctx);
            throw new PyNameError("missing");
        }
        PyExecUnits.RegisterNamed("frame-owner-test","frames.py",Body);
        var code=Assert.IsType<PyCompiledExecObject>(PyCompiledExecObject.Compile("@compile-unit",
            ["frame-owner-test",PyOps.BuiltinFunction("compile"),"x=missing","frames.py","exec"]));
        Assert.Throws<PyNameError>(()=>code.Execute([code,new PyDict()],[]));
        Assert.Null(holder!.State.ActiveTopCode); Assert.Same(code,captured!.ExecutingCode);
        var frame=new PyNativeFrame("frames.py","<module>",1,captured);
        Assert.Same(code,frame.GetAttr("f_code"));
        Assert.Throws<PyRuntimeError>(()=>new PyNativeFrame("wrong.py","<module>",1,captured));
        Assert.Throws<PyRuntimeError>(()=>new PyNativeFrame("frames.py","wrong",1,captured));
    }

    [Fact]
    public void FilenameBoundToRealDelegateAndNotAnExecution()
    {
        int runs=0;void Body(object scope){runs++;PyExecUnits.StoreTop(scope,"n",PyExecUnits.OwnedConstant(scope,1024L));}
        PyExecUnits.RegisterNamed("code-owner-test","file.py",Body);
        object? Make(string file)=>PyCompiledExecObject.Compile("@compile-unit",
            ["code-owner-test",PyOps.BuiltinFunction("compile"),"n=1024",file,"exec"]);
        var a=Assert.IsType<PyCompiledExecObject>(Make("file.py"));var b=Assert.IsType<PyCompiledExecObject>(Make("file.py"));
        Assert.Throws<PyRuntimeError>(()=>Make("other.py")); Assert.Equal(0,runs);
        Assert.NotSame(a,b); Assert.Equal("file.py",a.GetAttr("co_filename"));
        var g=new PyDict();var h=new PyDict();var other=new PyDict();
        a.Execute([a,g],[]);a.Execute([a,h],[]);b.Execute([b,other],[]);
        Assert.Equal(3,runs);Assert.True(g.TryGet("n",out var first));Assert.True(h.TryGet("n",out var second));
        Assert.True(other.TryGet("n",out var independent));Assert.Same(first,second);Assert.NotSame(first,independent);
    }
}
#endif

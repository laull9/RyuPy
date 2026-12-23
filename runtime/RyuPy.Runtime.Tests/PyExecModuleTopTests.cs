#if NATIVE_EXEC_UNITS
// 旧实例、替代模块和同名但不同代码不能冒用调用方委托。
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
public class PyExecModuleTopTests
{
    [Fact]
    public void RequiresActualSourceOwnerAndAuthenticGlobals()
    {
        static void Origin(object c) { }
        static void Other(object c) { }
        static void Body(object c) {PyExecUnits.StoreTop(c,"read",PyExecUnits.LoadTop(c,"token"));}
        PyExecUnits.Register("owned-module-top-test",Body);
        var a=new PyCompiledModuleCode("one","","one.py",false,Origin);
        var built=new PyDict();built.Set("token",51L);
        var state=new PyModuleInstanceState(a);var ctx=new PyModuleExecutionContext(state,built);
        var run=PyOps.BuiltinFunction("exec");
        Assert.Throws<PyNotImplementedError>(()=>PyExecUnits.ModuleTop(ctx,Other,"@exec-module-unit","owned-module-top-test",run,"read = token"));
        Assert.False(state.NativeGlobals!.TryGet("__builtins__",out _));
        PyExecUnits.ModuleTop(ctx,Origin,"@exec-module-unit","owned-module-top-test",run,"read = token");
        Assert.True(state.NativeGlobals.TryGet("__builtins__",out var fresh));Assert.Same(built,fresh);
        Assert.True(state.NativeGlobals.TryGet("read",out var value));Assert.Equal(51L,value);
        foreach(var code in new[]{a with{IsPackage=true},a with{Name="__main__"},a with{StockEntry=true},a with{StockModule=true},a with{Execute=Other}}){
            var denied=new PyModuleInstanceState(code);
            Assert.Throws<PyNotImplementedError>(()=>PyExecUnits.ModuleTop(new PyModuleExecutionContext(denied,built),Origin,"@exec-module-unit","owned-module-top-test",run,"read = token"));
            Assert.False(denied.NativeGlobals!.TryGet("read",out _));
        }
    }
}
#endif

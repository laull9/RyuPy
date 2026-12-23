#if NATIVE_COMPILE_UNITS
// 不污染全局缓存或 builtins；伪造对象、失效缓存见证及一次目标的消费均在本测试局部完成。
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
public class PyGetattrCodeTargetTests
{
    [Fact]
    public void SamePublicNameAndCallableAreNotAnIssuedReceiver()
    {
        PyNativeModules.Register();
        var actual=PyModules.Import("builtins");
        Assert.True(PyModules.IsCanonicalCodeBuiltinReceiver(actual,"len"));
        var canonical=PyOps.BuiltinFunction("exec");
        var fake=new PyModule("builtins","","",()=>{},_=>canonical,(_,_,_)=>{},isNativeRegistration:true) {State=2};
        Assert.False(PyModules.IsCanonicalCodeBuiltinReceiver(fake,"exec"));
        Assert.False(PyModules.MatchesCanonicalCodeBuiltinReceiver(actual,fake,actual,"len"));
        Assert.False(PyModules.MatchesCanonicalCodeBuiltinReceiver(actual,actual,fake,"len"));
        var captured=PyGetattrCodeTarget.Capture([PyOps.BuiltinFunction("getattr"),fake,"exec"]);
        Assert.Throws<PyNotImplementedError>(()=>PyGetattrCodeTarget.Take(captured,"exec"));
        Assert.Throws<PyRuntimeError>(()=>PyGetattrCodeTarget.Take(captured,"exec"));

        var replacement=PyOps.BuiltinFunction("len");
        var other=new PyModule("builtins","","",()=>{},_=>replacement,(_,_,_)=>{});
        var selected=PyGetattrCodeTarget.Capture([PyOps.BuiltinFunction("getattr"),other,"exec"]);
        Assert.Same(replacement,PyGetattrCodeTarget.Take(selected,"exec"));
        Assert.Throws<PyRuntimeError>(()=>PyGetattrCodeTarget.Take(selected,"exec"));
    }
}
#endif

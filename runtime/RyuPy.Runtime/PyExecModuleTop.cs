#if NATIVE_EXEC_UNITS
// 显式普通文件顶层的隐藏环境从私有 CIL 签名传入，不用线程环境或可变名称查找。
namespace RyuPy.Runtime;
public static partial class PyExecUnits
{
    /// <summary>仅真实模块入口可提供自身委托和本次实例环境。替代目标只收到一个源码参数。</summary>
    public static object? ModuleTop(object caller,PyModuleExecute origin,string op,string token,object? target,string source)
    {
        if (caller is not PyModuleExecutionContext { State: { NativeGlobals: { } g, Code: { IsPackage:false, StockEntry:false, StockModule:false } code } } c
            || code.Name=="__main__" || code.Execute!=origin || PyProvider.Current is not null)
            throw new PyNotImplementedError("implicit exec requires its original native module initializer");
#if NATIVE_COMPILE_UNITS
        target=PyGetattrCodeTarget.Take(target,"exec");
#endif
        if (!ReferenceEquals(target,PyOps.BuiltinFunction("exec")))
            return PyOps.CallValue(target,[source],[],[]);
        // CP 在真正执行前补缺键，值来自当前 frame 的已捕获 builtins，而非进程级默认副本。
        if (!g.TryGet("__builtins__",out var b))g.Set("__builtins__",b=c.BuiltinsView);
        // CP3.9 在同 globals 的隐式 exec 顶层沿用旧 frame builtins，3.12 改读新值；
        // 两版新函数的环境也不一定等同顶层。未选择解释器语义时不猜测，且不写正文前缀。
        if(!ReferenceEquals(b,c.BuiltinsView))
            throw new PyNotImplementedError("implicit exec with replaced module builtins is version-dependent");
        if(op=="@exec-module-unit-syntax")throw PyExecSyntaxError.Create(token,source);
        if(op!="@exec-module-unit" || b is not PyDict builtins)
            throw new PyNotImplementedError("implicit module exec requires a frozen body and native builtins dictionary");
        return Execute(Lookup(token),new PyExecConstants(),g,g,builtins);
    }
}
#endif

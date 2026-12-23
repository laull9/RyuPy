#if NATIVE_COMPILE_UNITS
// 一次私有调用目标；getter、receiver、返回可调用对象按 Python 顺序求值。绝不发布包装器为用户值。
namespace RyuPy.Runtime;
internal sealed class PyGetattrCodeTarget(object? value,string operation,bool canonical)
{
    private bool used;
    internal static object Capture(object?[] args)
    {
        if(args.Length!=3 || args[2] is not string name || name is not ("exec" or "compile" or "eval"))
            throw new PyRuntimeError("invalid compiled getattr capture");
        bool trusted=ReferenceEquals(args[0],PyOps.BuiltinFunction("getattr"))
            && PyModules.IsCanonicalCodeBuiltinReceiver(args[1],name);
        object? actual=PyOps.CallValue(args[0],[args[1],name],[],[]);
        trusted=trusted&&PyModules.IsCanonicalCodeBuiltinReceiver(args[1],name);
        return new PyGetattrCodeTarget(actual,name,trusted);
    }
    internal static object? Take(object? valueOrCapture,string expected)
    {
        if(valueOrCapture is not PyGetattrCodeTarget target)return valueOrCapture;
        target.Consume(expected);
        if(ReferenceEquals(target.Value,PyOps.BuiltinFunction(expected))&&!target.Canonical)
            throw new PyNotImplementedError("compiled getattr requires the actual canonical builtin module and getter");
        return target.Value;
    }
    internal object? ConsumeForStorage(string expected,out bool trusted)
    {
        Consume(expected);
        trusted=Canonical&&ReferenceEquals(Value,PyOps.BuiltinFunction(expected));
        return Value;
    }
    private void Consume(string expected)
    {
        if(used||Operation!=expected)throw new PyRuntimeError("invalid or reused compiled getattr capture");
        used=true;
    }
    private object? Value=>value;
    private string Operation=>operation;
    private bool Canonical=>canonical;
    internal static object? CallEval(object?[] args)
    {
        if(args.Length is <3 or >4 || args[0] is not PyGetattrCodeTarget)
            throw new PyRuntimeError("invalid compiled getattr eval call");
        var target=Take(args[0],"eval");
        return ReferenceEquals(target,PyOps.BuiltinFunction("eval"))
            ? PyCompiledExecObject.Evaluate(args[1..],[])
            : PyOps.CallValue(target,args[1..],[],[]);
    }
}
#endif

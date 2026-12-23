#if NATIVE_SOURCE_GENERATOR_PROOF
// 编译器实际有限调用的入口；只执行已链接正文，不按等值文本认领任意code。替代compile完全按原实参调用。
using System;

namespace RyuPy.Runtime;

public sealed partial class PyCompiledExecObject
{
    internal static object? CompileGenerated(string operation, object?[] args)
    {
        if (args.Length != 8) throw new PyRuntimeError("invalid generated compile call site");
        object? target = PyGetattrCodeTarget.Take(args[1], "compile");
        // 参数2是编译时已核原文；参数5才是真实本次生成器结果，绝不把原文代替真实参数。
        if (!ReferenceEquals(target, PyOps.BuiltinFunction("compile")))
            return PyOps.CallValue(target, [args[5], args[3], args[4]], [], []);
        if (args[2] is not string expected || args[5] is not string actual
            || args[6] is not PyFunction || !ReferenceEquals(args[6],args[7])
            || !String.Equals(expected,actual,StringComparison.Ordinal))
            throw new PyNotImplementedError("generated source has no actual compiled generator provenance");
        string mapped = operation switch
        {
            "@compile-generated-unit" => "@compile-unit",
            "@compile-generated-unit-syntax" => "@compile-unit-syntax",
            "@compile-generated-unit-refused" => "@compile-unit-refused",
            _ => throw new PyRuntimeError("invalid generated compile operation"),
        };
        return Compile(mapped,[args[0],target,actual,args[3],args[4]]);
    }
}
#endif

#if NATIVE_SOURCE_GENERATOR_PROOF
// 编译器实际有限调用的入口；只执行已链接正文，不按等值文本认领任意code。替代compile完全按原实参调用。
using System;

namespace RyuPy.Runtime;

public sealed partial class PyCompiledExecObject
{
#if NATIVE_SOURCE_COMPANION
    // 仅编译器封闭调用边消费：真实wrapper与真实生成者分别匹配定义点私有身份。
    // 不在失败支路执行任何业务；调用者仍通过原实际callable及已经求完的实参运行。
    internal static bool SourceCompanionGuard(object?[] args) =>
        args.Length == 6 && args[0] is PyFunction && ReferenceEquals(args[0], args[1])
        && args[2] is string expected && args[3] is string actual
        && args[4] is PyFunction && ReferenceEquals(args[4], args[5])
        && String.Equals(expected, actual, StringComparison.Ordinal);
#endif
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

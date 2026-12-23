#if NATIVE_COMPILE_UNITS
// eval 仅消费编译器封存的 exec-mode 根对象。不会解析字符串、按属性模拟 code 或解释任意字节码。
namespace RyuPy.Runtime;
public sealed partial class PyCompiledExecObject
{
    internal static bool EvaluationAdmitted { get; private set; }

    /// <summary>已链接成功的 compile 站点和真实 eval 读取缺一不可；不能复活已删除的内建。</summary>
    public static void AdmitCompiledEvaluationSites()
    {
        AdmitCompiledSites();
        if (EvaluationAdmitted) return;
        if (!PyModuleBuiltins.Default.TryGet("eval", out _))
            PyModuleBuiltins.Default.Set("eval", PyOps.BuiltinFunction("eval"));
        EvaluationAdmitted = true;
    }

    internal static object Evaluate(object?[] args, string[] keywords)
    {
        if (!EvaluationAdmitted || PyProvider.Current is not null || keywords.Length != 0
            || args.Length is < 2 or > 3 || args[0] is not PyCompiledExecObject code
            || args[1] is not PyDict g || args.Length == 3 && args[2] is not (PyNone or PyDict))
            throw new PyNotImplementedError("native eval requires a certified exec-mode code object and explicit plain dictionary namespaces");

        int kind = PyTraceback.CompiledNativeCallSite(out var callerGlobals, out var callerBuiltins, out _);
        if (kind is not (1 or 2))
            throw new PyNotImplementedError("native eval has no certified caller frame");
        if (!g.TryGet("__builtins__", out var builtins))
        {
            // Legacy 静态槽不是 Python 字典，也没有权威的 caller builtins；不能填入进程默认表。
            if (kind != 1 || callerBuiltins is not PyDict captured)
                throw new PyNotImplementedError("native eval cannot inherit unproven caller builtins");
            g.Set("__builtins__", builtins = captured);
        }
        if (builtins is not PyDict b || (kind == 1 && ReferenceEquals(g, callerGlobals)
            && !ReferenceEquals(b, callerBuiltins)))
            throw new PyNotImplementedError("native eval requires a stable native builtins dictionary");
        var l = args.Length == 3 && args[2] is PyDict local ? local : g;
        // 与 exec(code) 同一委托、常量池与根身份；重复调用只更新本次执行的环境。
        return PyExecUnits.Execute(code._body, code._constants, g, l, b, code);
    }
}
#endif

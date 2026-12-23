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

        var l = args.Length == 3 && args[2] is PyDict local ? local : g;
        return code.EvaluateNamespaces(g, l);
    }

    internal object EvaluateNamespaces(PyDict g, PyDict l)
    {
        if (!g.TryGet("__builtins__", out var builtins))
        {
            // 只有缺键才读取本次调用者。Legacy 静态槽无权威捕获，不能伪造进程默认表。
            if (PyTraceback.CompiledNativeCallSite(out _, out var callerBuiltins, out _) != 1
                || callerBuiltins is not PyDict captured)
                throw new PyNotImplementedError("native eval cannot inherit unproven caller builtins");
            g.Set("__builtins__", builtins = captured);
        }
        // 即使 g 就是调用方 globals，显式 eval(code, g) 也选实际的新 builtins。
        // 这与 3.9 对比 3.12 的 implicit exec(string) 分叉不同。
        if (builtins is not PyDict b)
            throw new PyNotImplementedError("native eval requires a native builtins dictionary");
        // 与 exec(code) 同一委托、常量池与根身份；重复调用只更新本次执行的环境。
        return PyExecUnits.Execute(_body, _constants, g, l, b, this);
    }
}
#endif

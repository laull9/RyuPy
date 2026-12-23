#if NATIVE_COMPILE_UNITS
// 返回值只活在本次独立执行架。源代码字典、逃逸函数及普通 exec 不保存这个槽。
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;
public static partial class PyExecUnits
{
    private sealed class ExpressionResult {internal bool Set;internal object? Value;}
    private static readonly ConditionalWeakTable<object,ExpressionResult> ResultSlots=new();
    private static object ExecuteExpression(PyModuleExecute body,object owner)
    {
        var slot=new ExpressionResult();
        ResultSlots.Add(owner,slot);
        try {
            body(owner);
            if(!slot.Set)throw new PyRuntimeError("compiled expression exited without a result");
            return slot.Value??PyNone.Instance;
        }
        finally{ResultSlots.Remove(owner);}
    }
    internal static object SetExpressionResult(object? owner,object? value)
    {
        if(owner is null||!ResultSlots.TryGetValue(owner,out var slot)||slot.Set)
            throw new PyRuntimeError("invalid compiled expression result owner");
        slot.Value=value;slot.Set=true;return PyNone.Instance;
    }
}
#endif

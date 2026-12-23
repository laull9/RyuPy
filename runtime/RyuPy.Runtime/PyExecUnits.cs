#if NATIVE_EXEC_UNITS
// 独立编译正文的原生委托。真实全局归属与本次顶层 locals 分离，绝不解释运行时文本。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

/// <summary>仅编译器选中的静态调用点可调用已链接正文；不是运行时字符串编译器。</summary>
public static partial class PyExecUnits
{
    private sealed record Unit(PyModuleExecute Body,string Filename,bool Expression);
    private sealed class Tables
    {
        internal readonly Dictionary<string, Unit> Code = new(StringComparer.Ordinal);
        internal readonly ConditionalWeakTable<object, PyDict> Active = new();
    }
    private static readonly Lazy<Tables> Registry = new(() => new Tables());

    /// <summary>登记不可变的编译器令牌与独立 CIL 委托；拒绝其它产物对同一令牌的覆盖。</summary>
    public static void Register(string token, PyModuleExecute body)=>RegisterUnit(token,"<string>",body);
#if NATIVE_COMPILE_UNITS
    /// <summary>真实来源文件与 CIL 委托共同绑定；不能仅改代码对象展示的文件名。</summary>
    public static void RegisterNamed(string token,string filename,PyModuleExecute body)=>RegisterUnit(token,filename,body);
    /// <summary>真实链接的表达式代码，返回值必须走私有执行架。</summary>
    public static void RegisterExpression(string token,string filename,PyModuleExecute body)=>RegisterUnit(token,filename,body,true);
#endif
    private static void RegisterUnit(string token,string filename,PyModuleExecute body,bool expression=false)
    {
        var registry = Registry.Value.Code;
        lock (registry)
        {
            if (registry.TryGetValue(token, out var old))
            {
                if (old.Body != body || old.Expression!=expression || !String.Equals(old.Filename,filename,StringComparison.Ordinal))
                    throw new PyNotImplementedError("multiple compiled exec product owners");
            }
            else registry.Add(token, new Unit(body,filename,expression));
        }
    }

    /// <summary>仅单元顶层使用的 LOAD_NAME。新函数仍使用其正常实例 globals。</summary>
    public static object? LoadTop(object context, string name)
    {
        if (!Registry.Value.Active.TryGetValue(context,out var locals)) throw new PyRuntimeError("inactive compiled exec frame");
        return locals.TryGet(name,out var item) ? item : PyModuleInstances.LoadName(context,name);
    }
    /// <summary>仅单元顶层使用的 STORE_NAME；不会写入同一上下文创建的函数 globals。</summary>
    public static void StoreTop(object context,string name,object? value)
    {
        if (!Registry.Value.Active.TryGetValue(context,out var locals)) throw new PyRuntimeError("inactive compiled exec frame");
        locals.Set(name,value);
    }
    /// <summary>仅链接的 exec 正文使用其代码常量表；普通模块未知来源不参与。</summary>
    public static object OwnedConstant(object context, object template) =>
        context is PyModuleExecutionContext { State.ExecConstants: { } code } ? code.Load(template)
            : throw new PyRuntimeError("compiled exec constant has no code owner");

    internal static object? Dispatch(string op, object?[] a)
    {
        // token 为只读编译器实参，不出现在 Python 用户调用中。
        string token = (string)a[0]!;
        object? target = a[1]; string source = (string)a[2]!;
#if NATIVE_COMPILE_UNITS
        target=PyGetattrCodeTarget.Take(target,"exec");
#endif
        if (!ReferenceEquals(target, PyOps.BuiltinFunction("exec")))
            return PyOps.CallValue(target,a[2..],[],[]);
        if (a.Length is <4 or >5 || a[3] is not PyDict globals
            || (a.Length == 5 && a[4] is not (PyNone or PyDict)))
            throw new PyNotImplementedError("compiled exec requires explicit plain dictionary namespaces");
        var localsView = a.Length == 5 && a[4] is PyDict l ? l : globals;
        if (!globals.TryGet("__builtins__",out var b)) globals.Set("__builtins__",b=PyModuleBuiltins.Default);
        if (op == "@exec-unit-syntax") throw PyExecSyntaxError.Create(token,source);
        if (op != "@exec-unit") throw new PyNotImplementedError("exec source is outside the compiled code-unit contract");
        if (b is not PyDict builtins) throw new PyNotImplementedError("compiled exec requires a native builtins dict");
        return Execute(Lookup(token),new PyExecConstants(),globals,localsView,builtins);
    }
    internal static PyModuleExecute Lookup(string token,string expectedFile="<string>",bool expression=false)
    {
        Unit? unit;
        var registry = Registry.Value;
        lock(registry.Code) registry.Code.TryGetValue(token,out unit);
        if(unit is null || unit.Expression!=expression || !String.Equals(unit.Filename,expectedFile,StringComparison.Ordinal)) throw new PyRuntimeError("compiled exec unit provenance mismatch");
        return unit.Body;
    }
    internal static object Execute(PyModuleExecute body,PyExecConstants constants,PyDict globals,PyDict localsView,PyDict builtins
#if NATIVE_COMPILE_UNITS
        ,PyCompiledExecObject? compiled=null
#endif
        )
    {
        var state=PyModuleInstanceState.ForExec(globals,constants);
#if NATIVE_COMPILE_UNITS
        state.ActiveTopCode=compiled;
#endif
        var owner = new PyModuleExecutionContext(state,builtins);
        var active=Registry.Value.Active;
        active.Add(owner,localsView);
        try {
#if NATIVE_COMPILE_UNITS
            if(compiled?.ExpressionMode==true)return ExecuteExpression(body,owner);
#endif
            body(owner);
        }
        finally {
            active.Remove(owner);
#if NATIVE_COMPILE_UNITS
            state.ActiveTopCode=null;
#endif
        }
        return PyNone.Instance;
    }
}
#endif

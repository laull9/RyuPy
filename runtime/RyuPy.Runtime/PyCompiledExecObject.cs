#if NATIVE_COMPILE_UNITS
using System;

namespace RyuPy.Runtime;

/// <summary>由编译器冻结的 exec 模式代码对象；本身不保存调用者字典，也不运行文本。</summary>
public sealed partial class PyCompiledExecObject : PyNativeObject
{
    internal static bool Admitted { get; private set; }
    private readonly PyModuleExecute _body;
    private readonly string _source,_filename;
    internal bool ExpressionMode {get;}
    private readonly PyExecConstants _constants=new();
    private PyCompiledExecObject(PyModuleExecute body,string source,string file,bool expression)
    { _body=body; _source=source; _filename=file; ExpressionMode=expression; }

    /// <summary>链接产物包含真实的 compile 能力才登记；用户删除后不会被重复恢复。</summary>
    public static void AdmitCompiledSites()
    {
        PyStaticExec.AdmitCompiledSites();
        if(Admitted)return;
        if(!PyModuleBuiltins.Default.TryGet("compile",out _))PyModuleBuiltins.Default.Set("compile",PyOps.BuiltinFunction("compile"));
        Admitted=true;
    }
    internal static object? Compile(string operation,object?[] args)
    {
        object? target=PyGetattrCodeTarget.Take(args[1],"compile");
        if(!ReferenceEquals(target,PyOps.BuiltinFunction("compile")))
            return PyOps.CallValue(target,args[2..],[],[]);
        if(args.Length!=5 || args[0] is not string token || args[2] is not string source ||
            args[3] is not string file || args[4] is not string mode || mode is not ("exec" or "eval"))throw new PyRuntimeError("invalid compiled call site");
        if(operation=="@compile-unit-syntax")throw PyExecSyntaxError.Create(token,source,file);
        if(operation!="@compile-unit")throw new PyNotImplementedError("source is outside the compiled code object contract");
        return new PyCompiledExecObject(PyExecUnits.Lookup(token,file,mode=="eval"),source,file,mode=="eval");
    }
    internal object Execute(object?[] args,string[] kw)
    {
        if(kw.Length!=0 || args.Length is <2 or >3 || args[1] is not PyDict globals ||
            (args.Length==3 && args[2] is not (PyNone or PyDict)))
            throw new PyNotImplementedError("compiled code requires explicit plain dictionary namespaces");
        var locals=args.Length==3 && args[2] is PyDict l ? l :globals;
        if(!globals.TryGet("__builtins__",out var builtins))globals.Set("__builtins__",builtins=PyModuleBuiltins.Default);
        if(builtins is not PyDict b)throw new PyNotImplementedError("compiled code requires native builtins");
        PyExecUnits.Execute(_body,_constants,globals,locals,b,this);
        return PyNone.Instance;
    }
    internal bool IsFrame(string filename,string function)=>
        function=="<module>" && String.Equals(filename,_filename,StringComparison.Ordinal);
    /// <inheritdoc/>
    public override string PythonRepr()=>throw new PyNotImplementedError("compiled code repr is not supported");
    internal bool SameDefinition(PyCompiledExecObject other)=>
        ExpressionMode!=other.ExpressionMode ? false : String.Equals(_source,other._source,StringComparison.Ordinal) ? true
            : throw new PyNotImplementedError("comparison of different compiled source structures is not supported");
    /// <inheritdoc/>
    public override string TypeName=>"code";
    /// <inheritdoc/>
    public override object GetAttr(string name)=>name switch{
        "co_filename"=>_filename,"co_name"=>"<module>","__class__"=>PyType.Get("code"),
        _=>throw new PyNotImplementedError($"native code field {name} is not supported"),
    };
}
#endif

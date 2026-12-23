// Python可观察的原生traceback节点与冷frame/code视图；行号来自真实传播点，身份来自真实激活。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

/// <summary>真实异常传播链节点；tb_next可写并拒绝循环，节点行号不随后续恢复改变。</summary>
public sealed class PyNativeTraceback : PyNativeObject
{
    // 只接受实际传播产生的节点，帧、显示快照和用户同名类型不构成 traceback。
    // tb_lasti 没有 CPython 指令偏移，构造入口明确拒绝，不伪造新链。
    internal static readonly PyNativeType Type = CreateType();

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("traceback", "builtins",
            static (_, _, _) => throw (PyBaseException)PyErrors.PrepareRaise(
                new PyNotImplementedError("types.TracebackType construction is not supported")),
            static value => value is PyNativeTraceback);
        type.SetAttr("__class__", PyType.Get("type"));
        type.SetAttr("__base__", PyBaseObject.Type);
        type.SetAttr("__bases__", new PyTuple([PyBaseObject.Type]));
        type.SetAttr("__mro__", new PyTuple([type, PyBaseObject.Type]));
        return type;
    }

    internal PyNativeFrame Frame { get; }
    internal int Line { get; }
    internal PyNativeTraceback? Next { get; private set; }
    internal PyNativeTraceback(PyNativeFrame frame, int line, PyNativeTraceback? next)
    { Frame = frame; Line = line; Next = next; }
    /// <inheritdoc/>
    public override string TypeName => "traceback";
    /// <inheritdoc/>
    public override object? GetAttr(string name) => name switch
    {
        "tb_next" => (object?)Next ?? PyNone.Instance,
        "tb_lineno" => (long)Line,
        "tb_frame" => Frame,
        "tb_lasti" => throw new PyNotImplementedError("native traceback has no CPython bytecode offset"),
        "__class__" => Type,
        _ => throw Missing(name),
    };
    /// <inheritdoc/>
    public override void SetAttr(string name, object? value)
    {
        if (name != "tb_next") throw new PyAttributeError("readonly attribute");
        if (value is not (null or PyNone or PyNativeTraceback))
            throw new PyTypeError($"expected traceback object, got '{PyRepr.TypeName(value)}'");
        var next = value as PyNativeTraceback;
        for (var node = next; node is not null; node = node.Next)
            if (ReferenceEquals(node, this)) throw new PyValueError("traceback loop detected");
        Next = next;
    }
}

/// <summary>同一逻辑激活共享一个frame视图；普通调用仅在实际观察时分配。</summary>
internal sealed class PyNativeFrame : PyNativeObject
{
    private readonly string _file;
    private readonly string _function;
    private readonly object? _origin;
    private PyNativeCode? _code;
    internal int Line;
    internal PyNativeFrame(string file, string function, int line, object? origin)
    {
        Line = line; _file = file; _function = function;
        // frame只需代码定义身份，不能因延迟f_code而额外保活整个函数及其闭包。
#if NATIVE_EXEC_UNITS
#if NATIVE_COMPILE_UNITS
        if(origin is ModuleExecutionSource {ExecutingCode:{ } top}) {
            if(!top.IsFrame(file,function))throw new PyRuntimeError("compiled execution and traceback origin disagree");
            _origin=top;return;
        }
#endif
        if (origin is PyFunction owned && PyExecConstants.Code(owned) is { } code)
        { _origin=code; return; }
#endif
        _origin = origin is PyFunction callable ? callable.Signature : origin;
    }
    /// <inheritdoc/>
    public override string TypeName => "frame";
    /// <inheritdoc/>
    public override object? GetAttr(string name) => name switch
    {
#if NATIVE_COMPILE_UNITS
        "f_code" when _origin is PyCompiledExecObject top => top,
#endif
        "f_code" => (_code ??= PyNativeCode.For(_file, _function, _origin))
            ?? throw new PyNotImplementedError("native frame code origin is not registered"),
        "f_lineno" => (long)PyTraceback.NativeFrameLine(this),
        "__class__" => PyType.Get("frame"),
        "f_lasti" or "f_locals" or "f_globals" or "f_builtins" or "f_back" or "f_trace"
            => throw new PyNotImplementedError($"native frame field {name} is not supported"),
        _ => throw Missing(name),
    };
}

/// <summary>只暴露真实编译来源，未知字节码字段明确拒绝。</summary>
internal sealed class PyNativeCode(string file, string function) : PyNativeObject
{
    private static readonly ConditionalWeakTable<object, PyNativeCode> Codes = new();
    internal static PyNativeCode? For(string file, string function, object? origin)
    {
        // 只有受信编译登记保证signature唯一映射函数体；宿主手造共享signature不构成证明。
#if NATIVE_EXEC_UNITS
        if (origin is PyNativeCode held)
            return Equals(held.GetAttr("co_filename"),file) && Equals(held.GetAttr("co_name"),function) ? held
                : throw new PyRuntimeError("exec frame and compiled origin disagree");
#endif
        object? key = origin is PyFunction callable ? callable.Signature : origin;
        CompiledCodeSource? source = key switch
        {
            PySignature signature => PyFunctionDefinition.Source(signature),
            ModuleExecutionSource module => module.Source,
            _ => null,
        };
        if (source is null) return null;
        if (!String.Equals(source.File, file, StringComparison.Ordinal))
            throw new PyRuntimeError("traceback frame and compiled origin disagree");
        if (Codes.TryGetValue(key!, out PyNativeCode? code)) return code;
        return FirstCode(key!, file, function);
    }
    // CWT命中不创建捕获file/function的闭包；工厂仅在首次f_code观察时分配。
    private static PyNativeCode FirstCode(object key, string file, string function) =>
        Codes.GetValue(key, _ => new(file, function));
    /// <inheritdoc/>
    public override string TypeName => "code";
    /// <inheritdoc/>
    public override object? GetAttr(string name) => name switch
    {
        "co_name" => function,
        "co_filename" => file,
        "__class__" => PyType.Get("code"),
        _ => throw new PyNotImplementedError($"native code field {name} is not supported"),
    };
}

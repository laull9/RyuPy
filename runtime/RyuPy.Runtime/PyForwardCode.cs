#if NATIVE_FROZEN_FORWARD
// 只接受经签名初始化器登记的静态、无 cell 的 CIL 函数。
// 保存的代码对象不是 Python 字节码，也不能创建或执行任意源码。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal sealed class PyForwardCode(PySignature signature, CompiledCodeSource unit, string qualname, long first, long kind)
    : PyNativeObject
{
    internal PySignature Signature => signature;
    internal CompiledCodeSource Unit => unit;
    internal PyCall? Entry { get; private set; }
    private static readonly ConditionalWeakTable<PySignature, PyForwardCode> Plans = new();
    private static readonly ConditionalWeakTable<PyFunction, PyForwardCode> Bootstrap = new();

    internal static void Register(PySignature key, long role)
    {
        if (role is not (1 or 2) || PyFunctionDefinition.Source(key) is not { IsInstance: false } source)
            throw Unsupported("signature");
        var (name, line) = PyFunctionDefinition.ForwardOrigin(key);
        if (name is null || line <= 0 || !Plans.TryAdd(key, new(key, source, name, line, role)))
            throw Unsupported("lexical proof");
    }

    internal static PyForwardCode Read(PyFunction target)
    {
        if (!Plans.TryGetValue(target.Signature, out var code) || target.Body.Target is not (null or PyFrozenForward)
            || target.Env is { Length: > 0 } || target.UsesSuper)
            throw new PyNotImplementedError("function code reflection is not supported");
        if (code.Entry is not null && code.Entry != target.Body) throw Unsupported("entry identity");
        code.Entry ??= target.Body;
        return code;
    }

    internal PyForwardCode Verify(PyFunction target, object? replacement)
    {
        if (replacement is not PyForwardCode next || next.Entry is null || !ReferenceEquals(unit, next.Unit))
            throw Unsupported("replacement source");
        if (ReferenceEquals(next, this)) return next;
        if (!Bootstrap.TryGetValue(target, out var original))
        {
            if (kind != 1 || next.Kind != 2) throw Unsupported("unverified callable");
            original = this;
            Bootstrap.Add(target, this);
        }
        if (next.Kind != 2 && !ReferenceEquals(next, original)) throw Unsupported("bootstrap identity");
        return next;
    }

    private long Kind => kind;
    public override string TypeName => "code";
    public override object GetAttr(string name) => name switch
    {
        "co_name" => qualname[(qualname.LastIndexOf('.') + 1)..],
        "co_qualname" => qualname,
        "co_filename" => Entry?.Target is PyFrozenForward e ? e.Filename : unit.File,
        "co_firstlineno" => first,
        "co_argcount" => (long)Array.FindAll(signature.Kinds, k => k == PyParamKind.PositionalOrKeyword).Length,
        "co_kwonlyargcount" => (long)Array.FindAll(signature.Kinds, k => k == PyParamKind.KeywordOnly).Length,
        "co_posonlyargcount" => 0L,
        "co_freevars" => new PyTuple([]),
        _ => throw Unsupported("code attribute " + name),
    };
    private static PyNotImplementedError Unsupported(string detail) =>
        new("unsupported static forwarding " + detail);
}

public sealed partial class PyFunction
{
    // 函数身份、字典、名称、默认对象与外层环境不变。只替换下一次调用读取的
    // 委托与签名，原调用仍执行已经进入的 CIL 栈帧；不得复用旧参数的下标。
    private void SwapForwardCode(object? value)
    {
        var current = PyForwardCode.Read(this);
        var next = current.Verify(this, value);
        if (ReferenceEquals(current, next)) return;
        string name = PyFunctionDefinition.GetQualname(this);
        var args = new object?[next.Signature.Names.Length];
        var defaults = new PyFunctionDefaults(next.Signature, args) { BindingOwner = this };
        defaults.Set("__defaults__", GetDefaultsMetadata("__defaults__"));
        defaults.Set("__kwdefaults__", GetDefaultsMetadata("__kwdefaults__"));
        PyFunctionDefaults.Register(args, defaults);
        PyFunctionDefinition.SetQualname(this, name);
        Defaults = args;
        Signature = next.Signature;
        Body = next.Entry!;
    }
}

public static partial class PyOps
{
    /// <summary>只在编译器已判定的闭包外形上登记静态转发权限，不按函数名或运行期字串猜测。</summary>
    public static void RegisterForwardSignature(object signature, long role) =>
        PyForwardCode.Register((PySignature)signature, role);
}
#endif

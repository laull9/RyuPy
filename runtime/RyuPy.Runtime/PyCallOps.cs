// 一等可调用对象的运行时入口：统一实参展开、原生异常身份分派与绑定错误。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>
/// 调用的运行时入口：一等函数调用、实参展开与绑定失败的错误构造。
/// </summary>
/// <remarks>
/// 静态直调由编译器直接生成，不经过这里；本文件只服务三条无法在编译期完成的路径：
/// <list type="bullet">
/// <item>调用可能为任意值的可调用对象（函数对象变量、参数传进来的函数）；</item>
/// <item>带 <c>*iterable</c> / <c>**mapping</c> 的调用（长度只有运行时知道）；</item>
/// <item>绑定会失败的调用（需要 Python 语义的 <c>TypeError</c>）。</item>
/// </list>
/// </remarks>
public static partial class PyOps
{
    /// <summary>共享的空实参数组；`CallValue` / `CallMethod` 没有关键字时复用。</summary>
    private static readonly object?[] EmptyObjects = [];

    /// <summary>返回共享空数组（调用方只读）。</summary>
    public static object?[] EmptyArray() => EmptyObjects;

    /// <summary>`*iterable` 实参的标记。</summary>
    private sealed class StarredArg
    {
        public object? Value { get; }

        public StarredArg(object? value) => Value = value;
    }

    /// <summary>给 `*iterable` 实参打标记；展开发生在 <see cref="CallValue"/>。</summary>
    public static object StarArg(object? value) => new StarredArg(value);

    /// <summary>写数组元素。</summary>
    public static void ArraySet(object array, long index, object? value) =>
        ((object?[])array)[index] = value;

    /// <summary>读数组元素。</summary>
    public static object? ArrayGet(object array, long index) => ((object?[])array)[index];

    /// <summary>内建构造名作为值使用时的类型对象（供 <c>isinstance</c> 等）。</summary>
    public static object TypeObject(string name) => PyType.Get(name switch
    {
        // 编译器内部用限定名避免与同名用户异常类的CLR引用冲突。
        "json.JSONDecodeError" => "JSONDecodeError",
        "zipfile.BadZipFile" => "BadZipFile",
        "binascii.Error" => "Error",
        "getopt.GetoptError" or "getopt.error" => "GetoptError",
        "io.UnsupportedOperation" => "UnsupportedOperation",
        "re.error" => "error",
        "xml.etree.ElementTree.ParseError" => "ParseError",
        "optparse.OptParseError" => "OptParseError",
        "optparse.OptionError" => "OptionError",
        "optparse.OptionConflictError" => "OptionConflictError",
        "optparse.OptionValueError" => "OptionValueError",
        "optparse.BadOptionError" => "BadOptionError",
        "optparse.AmbiguousOptionError" => "AmbiguousOptionError",
        "dataclasses.FrozenInstanceError" => "FrozenInstanceError",
        _ => name,
    });

    /// <summary>绑定失败：抛出带给定消息的 <c>TypeError</c>。</summary>
    /// <remarks>
    /// 返回值只是为了让 MIR 把它当成普通表达式；函数永远抛异常。
    /// <paramref name="kind"/> 保留错误种类，便于将来做更细的映射。
    /// </remarks>
    public static object? ArgError(int kind, string message) =>
        throw new PyTypeError(message);

    /// <summary>调用任意可调用值：<c>f(args, *rest, **kwargs)</c>。</summary>
    public static object? CallValue(
        object? callable,
        object?[] rawArgs,
        object?[] rawNames,
        object?[] rawValues
    )
    {
        var (args, names, values) = FlattenArgs(rawArgs, rawNames, rawValues, callable is PyType { Name: "type" });
        return callable switch
        {
            PyType type when IsBuiltinConstructor(type.Name) => PyOps.CallBuiltin(type.Name, args, names, values),
            PyType type when PyExceptionHierarchy.IsSubclass(type.Name, "Warning") =>
                ConstructWarning(type.Name, args, names),
            PyType type when ReferenceEquals(type, PyModuleIdentity.Root) => PyModuleConstructor.Create(args, names, values),
            PyType { Name: "NoneType" } => args.Length == 0 && names.Length == 0
                ? PyNone.Instance
                : throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError("NoneType takes no arguments")),
            PyType { Name: "ellipsis" } => PyEllipsis.Create(args, names),
            PyType { Name: "_TypedDictMeta" } => throw new PyNotImplementedError("direct TypedDict metaclass construction is not supported"),
            PyType { Name: "NotImplementedType" } => PyNotImplemented.Create(args, names),
            PyType { Name: "error" } => PyRegex.ConstructError(args, names, values),
            PyType { Name: "JSONDecodeError" } => PyJsonModule.ConstructError(args, names, values),
            PyType { Name: "UnsupportedOperation" } => PyUnsupportedOperation.Construct(args, names),
            PyType { Name: "SyntaxError" or "ParseError" } type => PySyntaxError.Construct(type.Name, args, names),
            PyType { Name: "BadZipFile" } => PyBadZipFile.Construct(args, names),
            PyType { Name: "GetoptError" } => PyGetoptError.Construct(args, names, values),
            PyType type when PyOptParseExceptions.IsType(type.Name) => PyOptParseExceptions.Construct(type.Name, args, names, values),
            // 专门异常构造协议优先；普通真实类型对象复用异常工厂，不制造包装callable。
            PyType type when PyExceptionTypes.IsKnown(type.Name) => PyExceptionConstructors.Create(type.Name, args, names),
            IPyNativeCallable native => native.Invoke(args, names, values),
            PyFunction function => function.Invoke(args, names, values),
            PyBuiltinFunction function => function.Invoke(args, names, values),
            PyNativeType type => type.Invoke(args, names, values),
            PyClass cls => cls.Invoke(args, names, values),
            PyBoundMethod method => method.Invoke(args, names, values),
            PyBuiltinMethod method => method.Invoke(args, names, values),
            PyStaticMethod staticMethod => CallValue(staticMethod.Value, args, names, values),
            PyClassMethod classMethod => CallValue(classMethod.Value, args, names, values),
            PyInstance instance => CallInstance(instance, args, names, values),
            _ => throw new PyTypeError(
                $"'{PyRepr.TypeName(callable)}' object is not callable"
            ),
        };
    }

    /// <summary>警告构造保留所有原始参数；拒绝关键字，不提前执行用户 str。</summary>
    private static PyBaseException ConstructWarning(string name, object?[] args, string[] names)
    {
        if (names.Length != 0) throw new PyTypeError($"{name}() takes no keyword arguments");
        return PyWarningTypes.Create(name, args);
    }

    /// <summary>作为值传递的受支持内建构造器；dataclass工厂等不能把list类型误判为不可调用。</summary>
    internal static bool IsBuiltinConstructor(string name) => name is
        "int" or "float" or "complex" or "str" or "bool" or "list" or "tuple" or "dict" or "set" or "frozenset"
        or "bytes" or "bytearray" or "slice" or "type" or "object" or "method";

    // 固定一参快速调用仍允许公共helper收到内部star标记，必须回原展开路径。
    internal static bool IsStarredArgument(object? value) => value is StarredArg;

    /// <summary>位置实参里是否含 <c>*iterable</c>。</summary>
    private static bool HasStarred(object?[] rawArgs)
    {
        foreach (object? arg in rawArgs)
        {
            if (arg is StarredArg)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>实参是否需要展开（含 <c>*</c> / <c>**</c>）。</summary>
    internal static bool NeedsFlatten(object?[] rawArgs, object?[] rawNames) =>
        HasStarred(rawArgs) || Array.IndexOf(rawNames, null) >= 0 || Array.IndexOf(rawNames, PyNone.Instance) >= 0;

    /// <summary>
    /// 展开 `*` / `**` 实参：位置数组里的 <see cref="StarredArg"/> 摊平，
    /// 名字为 <c>None</c> 的关键字项按映射展开。
    /// </summary>
    private static readonly string[] EmptyNames = [];

    internal static (object?[] Args, string[] Names, object?[] Values) FlattenArgs(
        object?[] rawArgs,
        object?[] rawNames,
        object?[] rawValues,
        bool typeCall = false
    )
    {
        // 没有关键字时数组已经是展开形态，直接复用，避免每次调用分配。
        if (rawNames.Length == 0 && !HasStarred(rawArgs))
        {
            return (rawArgs, EmptyNames, rawValues);
        }
        // 有关键字但没有 `*` / `**`：位置实参可以直接复用，只转换关键字名。
        if (!NeedsFlatten(rawArgs, rawNames))
        {
            var plainNames = new string[rawNames.Length];
            for (int i = 0; i < rawNames.Length; i++)
            {
                plainNames[i] = rawNames[i] as string ?? PyRepr.Str(rawNames[i]);
            }
            return (rawArgs, plainNames, rawValues);
        }
        // 既有快返回之后才检查；OD/proxy 在进入 binder 前查重，普通 dict 仍走原路径。
        bool mergeKeywords = PyMappingProxyConsumers.NeedsKeywordMerge(rawNames, rawValues);
        var args = new List<object?>(rawArgs.Length);
        foreach (object? arg in rawArgs)
        {
            if (arg is StarredArg starred)
            {
                if (typeCall && rawArgs.Length == 1 && starred.Value is null or PyNone or long or int or bool or double)
                    throw new PyTypeError($"type() argument after * must be an iterable, not {PyRepr.TypeName(starred.Value)}");
                foreach (object? item in ToSequence(starred.Value))
                {
                    args.Add(item);
                }
            }
            else
            {
                args.Add(arg);
            }
        }

        if (mergeKeywords)
        {
            var keywords = PyMappingProxyConsumers.Keywords(rawNames, rawValues);
            return ([.. args], keywords.Names, keywords.Values);
        }

        var names = new List<string>(rawNames.Length);
        var values = new List<object?>(rawValues.Length);
        for (int i = 0; i < rawNames.Length; i++)
        {
            object? name = rawNames[i];
            object? value = rawValues[i];
            if (name is null or PyNone)
            {
                // `**mapping`：接受字典及原生 dict 子类；任意 Mapping 协议仍单独验收。
                PyDict? mapping = value as PyDict ?? (value as IPyNativeMapping)?.Dictionary;
                // 核心iter覆盖在类完成/late守卫处拒绝；真实dict来源沿根存储而非业务keys覆盖。
                if (value is PyDictInstance derived) mapping = derived.Payload;
                if (mapping is null)
                {
                    if (typeCall && value is PyInstance or IPyForeignObject)
                        throw new PyNotImplementedError("type() custom keyword mapping is not supported");
                    if (typeCall)
                        throw new PyTypeError($"type() argument after ** must be a mapping, not {PyRepr.TypeName(value)}");
                    throw new PyTypeError(
                        $"argument after ** must be a mapping, not "
                            + $"'{PyRepr.TypeName(value)}'"
                    );
                }
                foreach (var (key, item) in mapping.Entries())
                {
                    if (key is not string text)
                    {
                        if (typeCall) throw new PyTypeError("keywords must be strings");
                        throw new PyTypeError(
                            $"keywords must be strings, not '{PyRepr.TypeName(key)}'"
                        );
                    }
                    names.Add(text);
                    values.Add(item);
                }
            }
            else
            {
                names.Add(name as string ?? PyRepr.Str(name));
                values.Add(value);
            }
        }
        return ([.. args], [.. names], [.. values]);
    }
    /// <summary>调用实例的 `__call__`。</summary>
    private static object? CallInstance(
        PyInstance instance,
        object?[] args,
        string[] names,
        object?[] values
    )
    {
        if (instance.ForeignInstance is { } foreign)
        {
            return foreign.Invoke(args, names, values);
        }
        instance.Class.GuardInheritedGenericProtocol("__call__");
        if (instance.Class.TryLookup("__call__", out PyClass owner, out object? call))
        {
            // 普通函数/静态与类方法继续按原规则调用；只为特殊槽的非普通值查冷合同。
            if (call is not (PyFunction or PyStaticMethod or PyClassMethod) && PyLocalCallSlot.Owns(instance))
                return PyLocalCallSlot.Invoke(call, owner, instance, args, names, values);
            return PyObject.InvokeBound(call, owner, instance, args, names, values);
        }
        throw new PyTypeError($"'{instance.Class.Name}' object is not callable");
    }

}

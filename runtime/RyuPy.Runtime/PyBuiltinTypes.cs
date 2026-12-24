// 类型判定与相关对象内建：保留真实类别及有限父链，未知协议不伪造类型关系。
using System;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    private static bool MatchesType(object? value, object? type) => type switch
    {
#if NATIVE_INT_SUBCLASS
        PyIntSubclass cls => value is PyIntSubclass.Value item && ReferenceEquals(item.Layout, cls),
        PyType root when value is PyIntSubclass.Value =>
            ReferenceEquals(root, PyType.Get("int")) || ReferenceEquals(root, PyBaseObject.Type),
        PyType root when value is PyIntSubclass =>
            ReferenceEquals(root, PyType.Get("type")) || ReferenceEquals(root, PyBaseObject.Type),
#endif
        PyTuple tuple => MatchesTuple(value, tuple),
        IPyForeignObject foreign when foreign.IsInstanceOf(PyType.Get("tuple")) => MatchesForeignTuple(value, foreign),
        IPyForeignObject foreign => foreign.IsInstanceOf(PyType.Get("type")) ? foreign.Accepts(value) : throw new PyTypeError("isinstance() arg 2 must be a type, a tuple of types, or a union"),
        PyTypingForm { Name: "ContextManager" } => PyAbc.ContextInstance(value),
        PyClass root when PyAbc.IsContextRoot(root) => PyAbc.ContextInstance(value),
        PyTypingAlias { Name: PyAbc.ContextAlias } => throw new PyTypeError("isinstance() argument 2 cannot be a parameterized generic"),
        PyTypingForm { Name: "Type" } => MatchesType(value, PyType.Get("type")),
        PyTypingForm { Name: "NoReturn" } => PyTypingNoReturn.RejectCheck(subclass: false),
        PyTypingForm { Name: "ClassVar" } => PyTypingClassVar.RejectRootCheck(subclass: false),
        PyTypingAlias { Name: "ClassVar" or "IO" or "Type" or "ContextManager" } => PyTypingGeneric.RejectRuntimeAlias(),
        PyTypingGenericAlias => PyTypingGeneric.RejectRuntimeAlias(),
        PyTypedDictType => PyTypedDictType.RejectRuntimeCheck(),
        // 到这里第二参数已经是合法的真实根类型；tuple短路仍由调用方逐项执行。
        PyType root when ReferenceEquals(root, PyBaseObject.Type) => true,
        // 外来检查仍交既有桥；真实模块代理亦为 PyModule，不把普通同名用户实例误判为模块。
        PyType root when ReferenceEquals(root, PyModuleIdentity.Root)
            && value is not (IPyForeignObject or PyInstance { ForeignInstance: not null }) => value is PyModule,
        // 内建 PyType 按名驻留；同名 PyClass 及普通实例不能冒充 None 单例。
        PyType { Name: "NoneType" } when value is not (IPyForeignObject or PyInstance { ForeignInstance: not null })
            => value is null or PyNone,
        PyType { Name: "complex" } => value is PyComplex,
        PyType root when ReferenceEquals(root, PySlice.Type) => value is PySlice,
        PyNativeType native => native.Accepts(value),
        PyClass protocol when ReferenceEquals(protocol, PyDateTimeTzInfo.Root) => value is PyDateTimeZone || PyObject.IsInstance(value, protocol),
        PyClass root when PyAbc.IsHashableRoot(root) => PyAbc.HashableInstance(value),
        PyClass abc when PyAbc.IsAbc(abc) => PyAbc.Accepts(abc, value),
        PyClass cls => PyObject.IsInstance(value, cls),
        PyType pyType => MatchesBuiltin(value, pyType.Name),
        _ => throw new PyTypeError(
            "isinstance() arg 2 must be a type, a tuple of types, or a union"
        ),
    };

    private static bool MatchesTuple(object? value, PyTuple tuple)
    {
        foreach (object? candidate in tuple.Items)
        {
            if (MatchesType(value, candidate))
            {
                return true;
            }
        }
        return false;
    }

    private static bool MatchesForeignTuple(object? value, IPyForeignObject foreignTuple)
    {
        IPyIterator iterator = foreignTuple.Iterate();
        while (iterator.MoveNext())
        {
            object? candidate = iterator.Current();
            if (MatchesType(value, candidate))
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>内建类型名匹配：覆盖 bool/int 子类型、用户异常链与容器。</summary>
    private static bool MatchesBuiltin(object? value, string expected) => value switch
    {
        IPyForeignObject foreign => foreign.IsInstanceOf(PyType.Get(expected)),
        PyInstance { ForeignInstance: { } foreignInstance } => foreignInstance.IsInstanceOf(PyType.Get(expected)),
        // 外部对象仍由真实外部类型判断；本地整数只接受真实数值载体，不按用户类名或转换槽猜测。
        // inspect 的真实整型枚举也是 int；不要用可伪造的 TypeName 反查注册表。
        _ when expected == "int" => PyInt.IsInt(value) || value is PyInspectKind,
        _ when expected == "bool" => value is bool,
        PyBaseException exception => exception.PythonClass is not null
            ? exception.PythonClass.IsSubclassOfBuiltin(expected)
            : PyExceptionHierarchy.IsSubclass(exception.PyTypeName, expected),
        PyTypedDictType => expected is "_TypedDictMeta" or "type" or "object",
        PyEllipsis => expected is "ellipsis" or "object",
        PyNamedTupleInstance => expected is "tuple" or "object",
        PyCodecInfo => expected is "tuple" or "object",
        PyCodecDevice => expected == "object",
        PyUrlResult => expected is "tuple" or "object",
        IPyNativeMapping => expected is "dict" or "object",
        PyNativeObject native => PyNativeType.LookupByName(native.TypeName)?.IsSubclassOfBuiltin(expected)
            ?? (string.Equals(native.TypeName, expected, StringComparison.Ordinal)
                // 仅补 Callable 的已证直接父边；原生类型登记与同名命中仍优先。
                || native is PyTypingAlias { Name: "Callable" }
                    && PyTyping.IsCallableAliasBase(native.TypeName, expected)),
        PyClass => expected == "type",
        PyType => expected == "type",
        PyBoundMethod => expected == "method",
        PyFunction => expected == "function",
        PyListInstance => expected is "list" or "object",
        PyDictInstance => expected is "dict" or "object",
        PyStringInstance => expected is "str" or "object",
        // 普通实例的实际类是 PyClass，不能用同名替代驻留 PyType。
        // object 与已证内建派生载体均由前置分支处理；普通类目标走真实类图。
        PyInstance => false,
        _ => string.Equals(PyRepr.TypeName(value), expected, StringComparison.Ordinal),
    };

    private static object BuiltinIsSubclass(object?[] args, string[] names)
    {
        RejectUnknownKeywords("issubclass", names);
        if (args.Length != 2)
        {
            throw new PyTypeError($"issubclass expected 2 arguments, got {args.Length}");
        }
        return IsSubclassOf(args[0], args[1]);
    }

    private static bool IsSubclassOf(object? child, object? parent) => parent switch
    {
        PyTuple tuple => IsSubclassOfTuple(child, tuple),
        IPyForeignObject foreign when foreign.IsInstanceOf(PyType.Get("tuple")) => IsSubclassOfForeignTuple(child, foreign),
        _ => IsSubclassOfCore(child, parent),
    };

    private static bool IsSubclassOfTuple(object? child, PyTuple tuple)
    {
        foreach (object? candidate in tuple.Items)
        {
            if (IsSubclassOf(child, candidate))
            {
                return true;
            }
        }
        return false;
    }

    private static bool IsSubclassOfForeignTuple(object? child, IPyForeignObject foreignTuple)
    {
        IPyIterator iterator = foreignTuple.Iterate();
        while (iterator.MoveNext())
        {
            object? candidate = iterator.Current();
            if (IsSubclassOf(child, candidate))
            {
                return true;
            }
        }
        return false;
    }

    private static bool IsSubclassOfCore(object? child, object? parent) => (child, parent) switch
    {
        (_, PyTypingForm { Name: "ContextManager" }) => PyAbc.TypingContextSubclass(child),
        (_, PyClass root) when PyAbc.IsContextRoot(root) => PyAbc.ContextSubclass(child),
#if NATIVE_INT_SUBCLASS
        (PyIntSubclass actual, PyIntSubclass target) => ReferenceEquals(actual, target),
        (PyIntSubclass, PyType root) => ReferenceEquals(root, PyType.Get("int")) || ReferenceEquals(root, PyBaseObject.Type),
        (PyIntSubclass, PyClass) or (PyClass or PyType, PyIntSubclass) => false,
#endif
        (_, PyTypingAlias { Name: PyAbc.ContextAlias }) => throw new PyTypeError("issubclass() argument 2 cannot be a parameterized generic"),
        (PyTypingAlias, PyTypingForm { Name: "Type" }) => PyTypingGeneric.RejectRuntimeAlias(),
        (PyType or PyClass or PyNativeType or PyTypedDictType, PyTypingForm { Name: "Type" }) =>
            IsSubclassOfCore(child, PyType.Get("type")),
        (_, PyTypingForm { Name: "Type" }) =>
            throw PyTypingGeneric.Error(new PyTypeError("issubclass() arg 1 must be a class")),
        (_, PyTypingForm { Name: "NoReturn" }) => PyTypingNoReturn.RejectCheck(subclass: true),
        (_, PyTypingForm { Name: "ClassVar" }) => PyTypingClassVar.RejectRootCheck(subclass: true),
        (_, PyTypingAlias { Name: "ClassVar" or "IO" or "Type" or "ContextManager" }) => PyTypingGeneric.RejectRuntimeAlias(),
        (_, PyTypingGenericAlias) => PyTypingGeneric.RejectRuntimeAlias(),
        (PyClass { IsTypingIoFamily: true }, PyClass { IsTypingGenericRoot: true }) =>
            throw PyTypingGeneric.Unsupported("typing IO Generic ancestry is not supported yet"),
        (PyType or PyNativeType, PyClass { IsTypingGenericRoot: true }) => false,
        (_, PyClass { IsTypingGenericRoot: true }) when child is not PyClass =>
            throw PyTypingGeneric.Error(new PyTypeError("issubclass() arg 1 must be a class")),
        (_, PyTypedDictType) => PyTypedDictType.RejectRuntimeCheck(),
        (PyClass or PyType or PyNativeType or PyTypedDictType, PyType root)
            when ReferenceEquals(root, PyBaseObject.Type) => true,
        (PyTypedDictType, PyType { Name: "dict" or "object" }) => true,
        (PyTypedDictType, _) => IsSubclassOf(PyType.Get("dict"), parent),
        (PyType { Name: "_TypedDictMeta" }, PyType { Name: "type" or "object" }) => true,
        (PyType { Name: "ellipsis" }, PyType { Name: "object" }) => true,
        (_, PyClass root) when PyAbc.IsHashableRoot(root) => PyAbc.HashableSubclass(child),
        (_, PyClass abc) when PyAbc.IsAbc(abc) => PyAbc.IsSubclass(child, abc),
        (PyNativeType derived, PyClass protocol) when derived.IsIdentitySubclassOf(protocol) => true,
        (_, PyNativeType meta) when PyAbc.IsCanonicalMetaclass(meta) => PyAbc.MetaSubclass(child),
        (PyNativeType derived, PyType root) when PyAbc.IsCanonicalMetaclass(derived) => PyAbc.MetaBuiltinAncestor(root),
        (PyNativeType derived, PyNativeType baseType) => derived.IsSubclassOf(baseType),
        // 真正驻留的object是合法class，但不可能派生任何已冻原生I/O类型；其它PyType边界保留。
        (PyType builtin, PyNativeType target) when ReferenceEquals(builtin, PyBaseObject.Type) && target.HasExactHierarchy => false,
#if NATIVE_MODULE_SUBCLASS
        (PyClass { HasModuleLayout: true }, PyType moduleRoot) when ReferenceEquals(moduleRoot, PyModuleIdentity.Root) => true,
#endif
        (PyType or PyNativeType or PyTypedDictType or PyClass { ForeignClass: null }, PyType root)
            when ReferenceEquals(root, PyModuleIdentity.Root) => ReferenceEquals(child, root),
        (PyNativeType derived, PyType builtin) => derived.IsSubclassOfBuiltin(builtin.Name),
        // 只为 canonical super 开放真实外部子类关系，不扩展其他 NativeType 的归属合同。
        (PyClass derived, PyNativeType native) when ReferenceEquals(native, PyLexicalSuper.Type) =>
            derived.ForeignClass is not null && PyForeignClassBridge.IsSubclass(derived, native),
        (IPyForeignObject foreignChild, PyNativeType native) when ReferenceEquals(native, PyLexicalSuper.Type) =>
            PyForeignClassBridge.IsSubclass(foreignChild, native),
        // 普通真实类不能继承有独立native载体的类型；无关系不是非法class参数。
        (PyClass declaration, PyNativeType target) when PyNativeTextDeclaration.IsDeclaration(declaration)
            => PyNativeTextDeclaration.IsSubclass(declaration, target),
        (PyClass, PyNativeType) => false,
        (PyClass derived, PyClass baseClass) => derived.IsSubclassOf(baseClass),
        (PyClass derived, IPyForeignObject foreignParent) =>
            PyForeignClassBridge.IsSubclass(derived, foreignParent),
        (PyClass { ForeignClass: { } derivedForeign }, PyType builtinParent) =>
            PyForeignClassBridge.IsSubclass(derivedForeign, builtinParent),
        (IPyForeignObject foreignChild, IPyForeignObject foreignParent) =>
            PyForeignClassBridge.IsSubclass(foreignChild, foreignParent),
        (IPyForeignObject foreignChild, PyClass baseClass) when !baseClass.IsTypingIoFamily =>
            PyForeignClassBridge.IsSubclass(foreignChild, baseClass),
        (IPyForeignObject foreignChild, PyType builtinParent) =>
            PyForeignClassBridge.IsSubclass(foreignChild, builtinParent),
        (PyType or PyNativeType or PyTypedDictType, PyClass target) when target.IsTypingIoFamily => false,
        (_, PyClass target) when target.IsTypingIoFamily => throw new PyTypeError("issubclass() arg 1 must be a class"),
        (PyType or PyNativeType, PyClass) => false,
#if NATIVE_TYPE_FACTORY
        (PyClass { IsTypeSubclass: true }, PyType b) when ReferenceEquals(b, PyType.Get("type")) => true,
#endif
        (PyClass derived, PyType builtin) => (derived.HasStringLayout && ReferenceEquals(builtin, PyType.Get("str")))
            || (derived.HasListLayout && ReferenceEquals(builtin, PyType.Get("list")))
            || (derived.HasDictLayout && ReferenceEquals(builtin, PyType.Get("dict")))
            || (derived.NamedTupleLayout is not null && ReferenceEquals(builtin, PyType.Get("tuple")))
            || derived.IsSubclassOfBuiltin(builtin.Name)
            || builtin.Name == "object",
        (PyType derived, PyType baseType) => derived.Name == baseType.Name
            || (derived.Name == "bool" && baseType.Name == "int")
            || PyExceptionHierarchy.IsSubclass(derived.Name, baseType.Name)
            // 已有同名、数值和异常关系早返；不在普通成功路径增加 typing 查表。
            || (derived.Name == "_CallableGenericAlias" && PyTyping.IsCallableAliasBase(derived.Name, baseType.Name)),
        _ => throw new PyTypeError(
            "issubclass() arg 1 must be a class, arg 2 must be a class or tuple of classes"
        ),
    };

    private static object BuiltinProperty(object?[] args, string[] names)
    {
        RejectUnknownKeywords("property", names);
        return args.Length switch
        {
            1 => new PyProperty(args[0]),
            2 => new PyProperty(args[0], args[1]),
            _ => throw new PyTypeError(
                $"property expected at most 2 arguments, got {args.Length}"
            ),
        };
    }

    private static object? BuiltinDescriptorWrapper(
        object?[] args,
        string[] names,
        string name,
        Func<object?, object> wrap
    )
    {
        RejectUnknownKeywords(name, names);
        return wrap(Single(name, args));
    }

    // 本族真实普通实例只由类型链的调用槽决定；实例同名字段不改变 callable。
    private static bool IsCallable(object? value) => value is PyInstance instance && (PyLocalCallSlot.Owns(instance) || instance.Class.IsTypingIoFamily || instance.Class.IsTypingGenericFamily)
        ? instance.Class.TryLookup("__call__", out _, out _) : value is PyType type
        && (IsBuiltinConstructor(type.Name) || ReferenceEquals(type, PyModuleIdentity.Root) || PyExceptionTypes.IsKnown(type.Name) || PyOptParseExceptions.IsType(type.Name) || type.Name is "JSONDecodeError" or "GetoptError" or "BadZipFile" or "error" or "UnsupportedOperation" or "ellipsis" or "NoneType" or "_TypedDictMeta") || value is
        IPyNativeCallable or PyFunction or PyBuiltinFunction or PyBuiltinMethod or PyNativeType or PyClass or PyBoundMethod or PyStaticMethod or PyClassMethod
        or PyInstance;
    private static object? BuiltinGetAttr(object?[] args, string[] names)
    {
        RejectUnknownKeywords("getattr", names);
        if (args.Length is < 2 or > 3)
        {
            throw new PyTypeError($"getattr expected 2 or 3 arguments, got {args.Length}");
        }
        string attr = args[1] as string
            ?? throw new PyTypeError("attribute name must be string");
        try
        {
            return PyObject.GetAttr(args[0], attr) ?? PyNone.Instance;
        }
        catch (PyAttributeError) when (args.Length == 3)
        {
            return args[2];
        }
    }

    private static object BuiltinHasAttr(object?[] args, string[] names)
    {
        RejectUnknownKeywords("hasattr", names);
        if (args.Length != 2)
        {
            throw new PyTypeError($"hasattr expected 2 arguments, got {args.Length}");
        }
        string attr = args[1] as string
            ?? throw new PyTypeError("attribute name must be string");
        try
        {
            PyObject.GetAttr(args[0], attr);
            return true;
        }
        catch (PyAttributeError)
        {
            return false;
        }
    }

    private static object? BuiltinSetAttr(object?[] args, string[] names)
    {
        RejectUnknownKeywords("setattr", names);
        if (args.Length != 3)
        {
            throw new PyTypeError($"setattr expected 3 arguments, got {args.Length}");
        }
        string attr = args[1] as string
            ?? throw new PyTypeError("attribute name must be string");
        PyObject.SetAttr(args[0], attr, args[2]);
        return PyNone.Instance;
    }
}

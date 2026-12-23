// Native contextlib root, not a collections.abc alias. ABCMeta itself is not emulated.
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

public static partial class PyAbc
{
    private static readonly Lazy<PyClass> ContextOwner = new(BuildContext);
    internal static PyClass ContextRoot => ContextOwner.Value;

    private static PyClass BuildContext()
    {
        // Materialize the actual empty-slot abc.ABC parent before fixing the abstract set.
        _ = CreateAttributes();
        var abc = new PyClass("ABC") { NativeDefinitionModule = "abc" };
        abc.SetAttr("__module__", "abc");
        abc.SetAttr("__slots__", new PyTuple([]));
        abc.FinalizeOrdinaryConstruction();
        abc.AbcAbstractNames = [];
        abc.Attributes["__abstractmethods__"] = new PyFrozenSet([]);
        var root = new PyClass("AbstractContextManager") { NativeDefinitionModule = "contextlib", BaseClass = abc };
        root.SetAttr("__module__", "contextlib");
        var enter = Method(root, "__enter__", ["self"], a => a[0]);
        var exit = Method(root, "__exit__", ["self", "exc_type", "exc_value", "traceback"], _ => PyNone.Instance);
        PyObject.SetAttr(enter, "__qualname__", "AbstractContextManager.__enter__");
        PyObject.SetAttr(exit, "__qualname__", "AbstractContextManager.__exit__");
        PyOps.FunctionModule(enter, "contextlib");
        PyOps.FunctionModule(exit, "contextlib");
        PyObject.SetAttr(exit, "__isabstractmethod__", true);
        AbstractFunctions.Add(exit);
        root.FinalizeOrdinaryConstruction();
        return root;
    }

    internal static bool IsContextRoot(object? cls) =>
        ContextOwner.IsValueCreated && ReferenceEquals(cls, ContextRoot);

    internal static bool NeedsMetaclass(PyClass cls) => cls.AbcAbstractNames is not null
        && ContextOwner.IsValueCreated && cls.IsSubclassOf(ContextRoot.BaseClass!);

    // 类改绑不主动刷新 ABC 检查；新虚拟注册只使旧的否定结果失效。
    private sealed record Check(bool Result, long Token);
    private static Check CheckContext(PyClass cls) => new(cls.IsSubclassOf(ContextRoot)
        || PyContextLib.HookTargetsRoot && HasClassMember(cls, "__enter__") && HasClassMember(cls, "__exit__"),
        RegistrationToken);
    private static readonly ConditionalWeakTable<PyClass, Check> ContextChecks = new();
    internal static bool ContextSubclass(object? child)
    {
        if (child is PyClass cls)
        {
            var cached = ContextChecks.GetValue(cls, CheckContext);
            if (cached.Result || cached.Token == RegistrationToken) return cached.Result;
            ContextChecks.Remove(cls);
            return ContextChecks.GetValue(cls, CheckContext).Result;
        }
        if (ReferenceEquals(child, PyExitStack.Type)) return true;
        if (child is PyNativeType) throw new PyNotImplementedError("native context class protocol is not verified");
        if (child is PyType t)
        {
            if (t.Name is "object" or "int" or "str" or "float" or "list" or "dict" or "tuple" or "bool") return false;
            throw new PyNotImplementedError("unverified context type");
        }
        throw new PyTypeError("issubclass() arg 1 must be a class");
    }

    internal static bool ContextInstance(object? value) => value switch
    {
        PyInstance { ForeignInstance: not null } or IPyForeignObject =>
            throw new PyNotImplementedError("foreign context protocol is not verified"),
        PyInstance instance => ContextSubclass(instance.Class),
        PyExitStack or PyGeneratorContext => true,
        PyBaseObject or PyTypingAlias or PyTypingForm => false,
        PyNativeObject => throw new PyNotImplementedError("native context protocol is not verified"),
        PyClass => false,
        _ => ContextSubclass(PyObject.TypeOf(value)),
    };

    internal static bool TypingContextSubclass(object? child)
    {
        if (child is PyTypingForm { Name: "ContextManager" }) return true;
        if (child is PyTypingAlias { IsNativeAlias: false }) return PyTypingGeneric.RejectRuntimeAlias();
        return ContextSubclass(child);
    }

    internal const string ContextAlias = "contextlib.AbstractContextManager";
    internal static object SubscribeContext(object? parameter)
    {
        // PEP 585 does not normalize, validate arity or share typing's cache.
        object?[] args = parameter is PyTuple tuple ? tuple.Items : [parameter];
        foreach (object? item in args)
            if (item is not (PyType or PyClass or PyTypingTypeVar))
                throw new PyNotImplementedError("native context alias currently supports class and TypeVar arguments");
        return new PyTypingAlias(ContextAlias, ContextRoot, args);
    }
}

public static partial class PyTyping
{
    // Only direct ContextManager[T] substitutions; do not intern against ContextManager[x].
    private static readonly PyTypingRawCache<PyTypingAlias> ContextSubstitutions = new(SubstituteContext);
    internal static object ResubscribeContext(PyTypingAlias receiver, object? parameter)
    {
        if (receiver.Parameters.Items.Length == 0)
            throw new PyTypeError(receiver.PythonRepr() + " is not a generic class");
        if (receiver.Name != "ContextManager" || receiver.Arguments is not [PyTypingTypeVar])
            throw new PyNotImplementedError("nested context manager substitution is not supported");
        return ContextSubstitutions.Subscribe(receiver, parameter);
    }

    private static object SubstituteContext(PyTypingAlias receiver, object? parameter)
    {
        object?[] args = parameter is PyTuple tuple ? tuple.Items : [parameter];
        if (args.Length != 1)
            throw new PyTypeError($"Too {(args.Length > 1 ? "many" : "few")} arguments for {receiver.PythonRepr()}; actual {args.Length}, expected 1");
        if (args[0] is not (PyType or PyClass or PyTypingTypeVar))
            throw new PyNotImplementedError("context substitution requires a class or TypeVar");
        return new PyTypingAlias(receiver.Name, receiver.Origin, args);
    }
}

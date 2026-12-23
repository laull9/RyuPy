// 普通原生异常的真实根初始化器：只消费已编译的单链Exception/BaseException布局。
// 保留ValueError既有描述符及其它特殊异常布局，不依赖用户可变类名或任意foreign对象。
using System;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal static class PyExceptionInitializer
{
    private static readonly PyType BaseRoot = PyType.Get("BaseException");
    private static readonly PyType ExceptionRoot = PyType.Get("Exception");
    private static readonly Method BaseInit = new(BaseRoot, null);
    private static readonly Method ExceptionInit = new(ExceptionRoot, null);

    internal static bool IsRoot(object? value) =>
        ReferenceEquals(value, BaseRoot) || ReferenceEquals(value, ExceptionRoot);
    internal static object Unbound(PyType root) =>
        ReferenceEquals(root, BaseRoot) ? BaseInit : ExceptionInit;

    // 只接受真实类祖先、生成的CLR异常工厂和本领域的一条基链；不读__class__/名称属性。
    private static PyType? ClassRoot(PyClass actual, PyClass? start, out bool related)
    {
        related = false;
        if (actual.ExceptionFactory is null || !PyExceptionMatch.IsLocalExceptionClass(actual)) return null;
        PyClass? slow = actual, fast = actual;
        for (PyClass? cls = actual; cls is not null; cls = cls.BaseClass)
        {
            if (cls.HasForeignHierarchy || cls.HasMultipleInheritance || cls.ExceptionFactory is null
                || cls.DataclassActive || cls.IsExportedExceptionFrozen
                || cls.HasStringLayout || cls.HasListLayout || cls.HasDictLayout
                || cls.NamedTupleLayout is not null || cls.HasEnumMetadata
                || cls.IsTypingIoFamily || cls.IsTypingGenericFamily || cls.IsNativeRuntimeClass)
                return null;
            related |= ReferenceEquals(cls, start);
            if (cls.BaseClass is null)
                return cls.BuiltinBase switch
                {
                    "BaseException" => BaseRoot,
                    "Exception" => ExceptionRoot,
                    _ => null,
                };
            if (cls.BuiltinBase is not null) return null;
            slow = slow?.BaseClass;
            fast = fast?.BaseClass?.BaseClass;
            if (fast is not null && ReferenceEquals(slow, fast)) return null;
        }
        return null;
    }

    private static PyType? ReceiverRoot(PyBaseException receiver, PyClass? start, out bool related)
    {
        related = false;
        if (receiver.ForeignObject is not null) return null;
        if (receiver.PythonClass is { } actual)
        {
            var root = ClassRoot(actual, start, out related);
            if (root is null || (ReferenceEquals(root, ExceptionRoot) != (receiver is PyException))) return null;
            return root;
        }
        // 不能借用其它CLR子类的原生特殊字段或未知外部壳。
        if (receiver.GetType() == typeof(PyException) && receiver.PyTypeName == "Exception") return ExceptionRoot;
        if (receiver.GetType() == typeof(PyBaseException) && receiver.PyTypeName == "BaseException") return BaseRoot;
        return null;
    }

    internal static bool TryClassInitializer(PyClass cls, out object? result)
    {
        var root = ClassRoot(cls, null, out _);
        result = root is null ? null : Unbound(root);
        return root is not null;
    }

    internal static bool TryBoundInitializer(PyBaseException receiver, out object? result)
    {
        var root = ReceiverRoot(receiver, null, out _);
        if (root is null) { result = null; return false; }
        if (receiver.PythonClass is { } cls
            && (cls.TryLookup("__getattribute__", out _, out _) || cls.TryLookup("__getattr__", out _, out _)))
            throw Unsupported();
        result = new Method(root, receiver);
        return true;
    }

    // 与普通super入口隔离：先验证实际接收者与起点，再发物理代理；只根__init__冷查找新增能力。
    internal static bool IsBoundOwner(PyClass owner, PyBaseException receiver) =>
        ReceiverRoot(receiver, owner, out bool related) is not null && related;

    internal static bool TryCreateSuper(PyClass start, PyBaseException receiver, out PySuper? result)
    {
        if (ReceiverRoot(receiver, start, out bool related) is null) { result = null; return false; }
        if (!related) throw new PyTypeError("super(type, obj): obj must be an instance or subtype of type");
        result = new PySuper(start, receiver);
        return true;
    }

    internal static bool TrySuperInitializer(PyClass start, PyBaseException receiver, out object? result)
    {
        var root = ReceiverRoot(receiver, start, out bool related);
        if (root is null) { result = null; return false; }
        if (!related) throw new PyTypeError("super(type, obj): obj must be an instance or subtype of type");
        result = new Method(root, receiver);
        return true;
    }

    private static PyNotImplementedError Unsupported() =>
        new("exception initializer requires an actual native ordinary exception layout");

    // 旧ValueError/专用根完全保留。普通异常的args反射才申请懒缓存；不扩大所有异常实例布局。
    // tuple保存原数组。重新初始化更换数组，外部仍持有的旧tuple不被突变。
    private sealed class ArgsView { internal PyTuple? Tuple; }
    private static readonly ConditionalWeakTable<PyBaseException, ArgsView> Views = new();
    private static readonly PyTuple EmptyArgs = new([]);

    internal static bool TryArgumentTuple(PyBaseException receiver, out object? result)
    {
        if (ReceiverRoot(receiver, null, out _) is null) { result = null; return false; }
        var view = Views.GetValue(receiver, static _ => new ArgsView());
        lock (view)
        {
            object?[] arguments = receiver.Args;
            if (arguments.Length == 0) { view.Tuple = null; result = EmptyArgs; return true; }
            if (view.Tuple is null || !ReferenceEquals(view.Tuple.Items, arguments))
                view.Tuple = new PyTuple(arguments);
            result = view.Tuple;
            return true;
        }
    }

    // 真正槽描述符的捕获对象：owner+receiver分别保留真实身份。不同根不会混同。
    internal sealed class Method(PyType owner, PyBaseException? receiver) : PyNativeObject, IPyNativeCallable
    {
        private PyType Owner => owner;
        private PyBaseException? Receiver => receiver;
        internal bool SameMethod(Method other) =>
            ReferenceEquals(owner, other.Owner) && ReferenceEquals(receiver, other.Receiver);
        internal long IdentityHash() => HashCode.Combine(RuntimeHelpers.GetHashCode(owner),
            receiver is null ? 0 : RuntimeHelpers.GetHashCode(receiver));
        public override string TypeName => receiver is null ? "wrapper_descriptor" : "method-wrapper";
        public override string PythonRepr() => receiver is null ? $"<slot wrapper '__init__' of '{owner.Name}' objects>"
            : $"<method-wrapper '__init__' of {PyRepr.TypeName(receiver)} object at 0x{RuntimeHelpers.GetHashCode(receiver):x}>";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" => "__init__",
            "__qualname__" => owner.Name + ".__init__",
            "__objclass__" => owner,
            "__self__" when receiver is not null => receiver,
            "__class__" => PyType.Get(TypeName),
            _ => throw Missing(name),
        };

        public object Invoke(object?[] args, string[] names, object?[] values)
        {
            try
            {
                int offset = receiver is null ? 1 : 0;
                if (args.Length < offset)
                    throw new PyTypeError($"descriptor '__init__' of '{owner.Name}' object needs an argument");
                object? self = receiver ?? args[0];
                if (self is not PyBaseException error)
                    throw WrongReceiver(self);
                var actual = ReceiverRoot(error, null, out _);
                if (actual is null) throw Unsupported();
                if (ReferenceEquals(owner, ExceptionRoot) && !ReferenceEquals(actual, ExceptionRoot))
                    throw WrongReceiver(error);
                if (names.Length != 0)
                    throw new PyTypeError($"{error.PyTypeName}() takes no keyword arguments");
                // 不再派发用户__init__；保实际异常/CLR catch身份、cause/context/traceback及其它字段。
                error.InitializePositionalArguments(offset == 0 ? args : args[offset..]);
                return PyNone.Instance;
            }
            catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
        }

        private PyTypeError WrongReceiver(object? self) =>
            new($"descriptor '__init__' requires a '{owner.Name}' object but received a '{PyRepr.TypeName(self)}'");
    }
}

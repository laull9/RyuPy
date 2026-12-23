// 虚拟子类只参与协议判断，不成为真实基类、静态授权、布局、抽象方法或方法解析顺序的来源。
using System;
using System.Runtime.CompilerServices;
using System.Threading;

namespace RyuPy.Runtime;

public static partial class PyAbc
{
    private static readonly Lazy<PyFunction> Register = new(BuildRegistration);
    private static readonly ConditionalWeakTable<PyClass, object> RegisteredMappings = new();
    private static readonly object Marker = new();
    private static long _registrationToken;
    internal static long RegistrationToken => Volatile.Read(ref _registrationToken);

    internal static bool IsRegistration(object? function) =>
        Register.IsValueCreated && ReferenceEquals(function, Register.Value);

    internal static bool TryRegistration(PyClass cls, out object? method)
    {
        method = null;
        if (!IsAbc(cls) || !ReferenceEquals(cls, RootType("Mapping"))) return false;
        method = new PyBoundMethod(cls, cls, Register.Value);
        return true;
    }

    private static PyFunction BuildRegistration()
    {
        var sig = PySignature.Create("ABCMeta.register", ["cls", "subclass"], ["pos", "pos"], ["0", "0"]);
        var fn = new PyFunction("register", sig, (self, args, names, values) =>
        {
            object?[] bound = PyBinder.Bind(sig, args, names, values, self.Defaults);
            return RegisterMapping(bound[0], bound[1]);
        }, [null, null], false);
        PyOps.FunctionModule(fn, "abc");
        PyObject.SetAttr(fn, "__qualname__", "ABCMeta.register");
        return fn;
    }

    private static object RegisterMapping(object? receiver, object? candidate)
    {
        PyClass root = RootType("Mapping");
        if (!ReferenceEquals(receiver, root))
            throw new PyNotImplementedError("register requires the canonical Mapping root");
        // 只接受已有的真实映射载体；按名称猜测内建或外部 class 会污染整张身份表。
        if (ReferenceEquals(candidate, PyType.Get("dict")) || ReferenceEquals(candidate, PyMappingProxy.Type)
            || ReferenceEquals(candidate, PyOrderedDict.Type)) return candidate!;
        if (ReferenceEquals(candidate, PyBaseObject.Type)) throw Cycle();
        if (candidate is not PyClass cls)
        {
            if (candidate is PyType or PyNativeType or IPyForeignObject or PyTypedDictType)
                throw Unsupported();
            throw new PyTypeError("Can only register classes");
        }
        if (cls.HasForeignHierarchy) throw Unsupported();
        if (cls.IsSubclassOf(root) || cls.HasDictLayout) return cls;
        if (root.IsSubclassOf(cls)) throw Cycle();
        // 被动检查真实冻结身份，不调用实例钩子、不读 __bases__、不依据同名用户元数据。
        if (!cls.CanRegisterVirtualMapping) throw Unsupported();
        lock (RegisteredMappings)
        {
            if (VirtualMapping(cls, root)) return cls;
            RegisteredMappings.Add(cls, Marker);
            Interlocked.Increment(ref _registrationToken);
        }
        return cls;

        static PyRuntimeError Cycle() => new("Refusing to create an inheritance cycle");
        static PyNotImplementedError Unsupported() => new("unverified virtual Mapping registration");
    }

    private static bool VirtualMapping(PyClass child, PyClass parent)
    {
        if (RegistrationToken == 0 || !IsAbc(parent) || !RootType("Mapping").IsSubclassOf(parent)
            || child.HasForeignHierarchy) return false;
        // 一次弱身份探测覆盖自身和真实父图，绝不把子类复制到强引用缓存。
        foreach (PyClass item in child.MroClasses())
            if (RegisteredMappings.TryGetValue(item, out _)) return true;
        return false;
    }
}

public sealed partial class PyClass
{
    // slots dataclass 的替代类已单独完成；只承认实际传入对象，不把其旧同名原类一并注册。
    internal bool CanRegisterVirtualMapping => _ordinaryFinalized && AbcAbstractNames is null
        && (HasOrdinaryLexicalLayout || DataclassActive && (DataclassSlotsReplacement || InheritsSlotDataclass));
}

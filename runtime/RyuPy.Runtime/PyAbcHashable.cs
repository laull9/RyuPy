// 真实非泛型Hashable根及hash槽关系：不调用hash、实例描述符或未认证native/foreign协议。
using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

public static partial class PyAbc
{
    // 此根独立于RootIdentities；不能借IsAbc获得泛型订阅、star或本地类发布权限。
    private static PyClass? _hashableRoot;
    private static PyClass BuildHashable()
    {
        var root = new PyClass("Hashable") { NativeDefinitionModule = "collections.abc", IsNativeRuntimeClass = true };
        // 无BaseClass/BuiltinBase的真实本地根直接指向object；不走普通MI词法凭据发放。
        root.SetAttr("__module__", "collections.abc");
        root.SetAttr("__slots__", new PyTuple([]));
        var method = Method(root, "__hash__", ["self"], _ => 0L);
        PyObject.SetAttr(method, "__qualname__", "Hashable.__hash__");
        PyObject.SetAttr(method, "__isabstractmethod__", true);
        AbstractFunctions.Add(method);
        root.FinalizeOrdinaryConstruction();
        // 与普通ABC相同的实际冻结抽象集合，不把本根加到其他ABC能力登记。
        root.AbcAbstractNames = ["__hash__"];
        root.Attributes["__abstractmethods__"] = new PyFrozenSet(["__hash__"]);
        _hashableRoot = root;
        return root;
    }
    internal static bool IsHashableRoot(object? value) =>
        _hashableRoot is { } root && ReferenceEquals(root, value);

    // 类型表的对象来自已知驻留内建载体，绝不比较候选类名。
    private static HashSet<PyType> TypeSet(params string[] names) =>
        new(names.Select(PyType.Get), ReferenceEqualityComparer.Instance);
    private static readonly Lazy<HashSet<PyType>> HashableBuiltins = new(() =>
        TypeSet("NoneType", "object", "bool", "int", "float", "complex", "str", "bytes", "tuple", "frozenset",
            "range", "dict_values", "type", "function", "method", "builtin_function_or_method", "method-wrapper",
            "property", "staticmethod", "classmethod", "generator"));
    private static readonly Lazy<HashSet<PyType>> UnhashableBuiltins = new(() =>
        TypeSet("bytearray", "list", "dict", "set", "dict_keys", "dict_items"));
    private static bool BuiltinHashSlot(PyType type)
    {
        if (HashableBuiltins.Value.Contains(type) || ReferenceEquals(type, PySlice.Type)) return true; // slice slot为当前3.12合同。
        if (UnhashableBuiltins.Value.Contains(type)) return false;
        if (PyBuiltinCursorTypes.Contains(type) || PyExceptionHierarchy.OwnsTypeIdentity(type)) return true;
        throw Unverified();
    }

    // 同已验证的ContextChecks：弱实际类对象；正缓存稳定，负缓存仅随真实Mapping注册token失效。
    private sealed record HashableCheck(bool Result, long Token);
    private static readonly ConditionalWeakTable<PyClass, HashableCheck> HashableChecks = new();
    private static HashableCheck CheckHashableClass(PyClass cls)
    {
        RequireOrdinaryHashAncestors(cls);
        return new(!cls.TryLookup("__hash__", out _, out object? raw) || raw is not null and not PyNone,
            RegistrationToken);
    }

    // 实际父图在普通类完成时固定；首次缓存查验祖先，不把native类的同名slot当普通根。
    private static void RequireOrdinaryHashAncestors(PyClass cls)
    {
        foreach (PyClass parent in cls.MroClasses())
        {
#if NATIVE_TYPE_FACTORY
            if (parent.PublishedMetaclass is not null) throw Unverified();
#endif
            if (!parent.HasOrdinaryHashSlots || parent.NativeDefinitionModule is not null
                || parent.IsNativeRuntimeClass || parent.HasForeignHierarchy || parent.HasEnumMetadata
                || parent.IsTypingGenericRoot || parent.IsTypingGenericFamily || parent.IsTypingIoFamily
                || parent.NamedTupleLayout is not null || parent.ExceptionFactory is not null || parent.AbcAbstractNames is not null)
                throw Unverified();
        }
    }

    private static void RequireHashableClass(PyClass cls)
    {
        if (IsHashableRoot(cls)) return;
#if NATIVE_TYPE_FACTORY
        if (cls.PublishedMetaclass is not null) throw Unverified();
#endif
        if (cls.HasForeignHierarchy || cls.NativeDefinitionModule is not null || cls.IsNativeRuntimeClass || cls.HasEnumMetadata
            || cls.IsTypingGenericRoot || cls.IsTypingGenericFamily || cls.IsTypingIoFamily
            || cls.NamedTupleLayout is not null || cls.ExceptionFactory is not null || cls.AbcAbstractNames is not null)
            throw Unverified();
        if (cls.HasStringLayout) { cls.RequireStringReady(); return; }
        if (cls.HasListLayout) { cls.RequireListReady(); return; }
        if (cls.HasDictLayout) { cls.RequireDictReady(); return; }
        if (!cls.HasOrdinaryHashSlots) throw Unverified();
        cls.RequireLexicalFactoryReady();
    }
    private static bool LocalClassHashSlot(PyClass cls)
    {
        // 专用布局实际守卫已经禁止改变hash槽；不放宽既有协议限制。
        if (IsHashableRoot(cls) || cls.HasStringLayout) return true;
        if (cls.HasListLayout || cls.HasDictLayout) return false;
        var cached = HashableChecks.GetValue(cls, CheckHashableClass);
        if (cached.Result || cached.Token == RegistrationToken) return cached.Result;
        HashableChecks.Remove(cls);
        return HashableChecks.GetValue(cls, CheckHashableClass).Result;
    }
    internal static bool HashableSubclass(object? child)
    {
        if (child is PyType type) return BuiltinHashSlot(type);
        if (child is PyClass cls)
        {
            RequireHashableClass(cls);
            return LocalClassHashSlot(cls);
        }
        if (child is PyNativeType or PyTypedDictType or IPyForeignObject) throw Unverified();
        throw new PyTypeError("issubclass() arg 1 must be a class");
    }
    private static bool HashableLocalInstance(PyInstance instance)
    {
        var cls = instance.Class;
        RequireHashableClass(cls);
        // 未认证的虚拟__class__或任意属性拦截不能被真实class检查静默掩盖。
        if (cls.TryLookup("__class__", out _, out _) || cls.TryLookup("__getattribute__", out _, out _))
            throw new PyNotImplementedError("Hashable instance class proxies are not supported");
        return LocalClassHashSlot(cls);
    }
    private static bool HashableClassObject(PyClass cls)
    {
        RequireHashableClass(cls);
        // 类对象拥有已证元类自身的hash，不因此暖实例类缓存。
        if (!IsHashableRoot(cls) && !cls.HasStringLayout && !cls.HasListLayout && !cls.HasDictLayout)
            RequireOrdinaryHashAncestors(cls);
        return true;
    }
    internal static bool HashableInstance(object? value) => value switch
    {
        IPyForeignObject or PyInstance { ForeignInstance: not null } or PyBaseException { ForeignObject: not null }
            => throw Unverified(),
        PyInstance instance => HashableLocalInstance(instance),
        PyClass cls => HashableClassObject(cls),
        PyType => true,
        PyBaseException { PythonClass: null } => BuiltinHashSlot((PyType)PyObject.TypeOf(value)),
        // CLR tuple子载体并不等于真实Python tuple类；namedtuple/url结果仍未认证。
        PyTuple tuple when tuple.GetType() == typeof(PyTuple) => BuiltinHashSlot((PyType)PyObject.TypeOf(tuple)),
        // 只对明确实际载体取已有canonical类型，不执行未知native的TypeName/GetAttr。
        null or PyNone or PyBaseObject or bool or int or long or BigInteger or double or float or PyComplex
            or string or PyBytes or PyByteArray or PyList or PyDict or PySet or PyFrozenSet or PyRange
            or PySlice or PyDictView or PyFunction or PyBoundMethod or PyBuiltinFunction or PyBuiltinMethod
            or PyProperty or PyStaticMethod or PyClassMethod or PyGenerator
            or PyIter or PySetIterator or PyRangeIter or PyDictLayoutIterator or PyEnumerateIter or PyZipIter
            => BuiltinHashSlot((PyType)PyObject.TypeOf(value)),
        _ => throw Unverified(),
    };
    private static PyNotImplementedError Unverified() =>
        new("Hashable relationship requires a verified local class or builtin type");
}

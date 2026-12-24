// 已签发ABC的真实元类反射；不是新的元类构造、注册、静态基类或布局能力。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyAbc
{
    private static readonly Lazy<PyNativeType> MetaOwner = new(BuildMetaclass);
    internal static PyNativeType Metaclass => MetaOwner.Value;
    internal static bool IsCanonicalMetaclass(object? value) =>
        MetaOwner.IsValueCreated && ReferenceEquals(value, MetaOwner.Value);

    private static PyNativeType BuildMetaclass()
    {
        // 不写全局短名原生类型表。公开同名类或导出替换不会得到真实元类身份。
        var meta = PyNativeType.DefineUnregistered("ABCMeta", "abc",
            static (_, _, _) => throw MetaUnsupported("construction"), MetaInstance);
        var type = PyType.Get("type");
        meta.SetAttr("__class__", type);
        meta.ConfigureExactHierarchy([type], [meta, type, PyBaseObject.Type], []);
        return meta;
    }

    internal static Dictionary<string, object?> CreateMetaAttributes() => new(StringComparer.Ordinal)
    {
        ["ABCMeta"] = Metaclass,
        // 该父类已是Context的实际物理父对象；不创建另一个同名类或赋予18根的资格。
        ["ABC"] = ContextRoot.BaseClass!,
    };

    // 只由实际冻结的抽象状态和已签发的物理父链证明；虚拟注册、duck typing、公有名字均不参与。
    internal static bool HasCanonicalMetaclass(PyClass cls)
    {
        if (!cls.HasCompletedAbcReflection) return false;
        if (IsAbc(cls) || NeedsMetaclass(cls)) return true;
        foreach (PyClass owner in cls.MroClasses())
            if (IsAbc(owner)) return true;
        return false;
    }

    private static bool ForeignOrProxy(object? value) => value is IPyForeignObject
        or PyInstance { ForeignInstance: not null } or PyBaseException { ForeignObject: not null }
        || value is PyClass cls && cls.HasForeignHierarchy;

    private static bool InstanceClassOverride(PyClass cls) =>
        cls.TryLookup("__class__", out _, out _) || cls.TryLookup("__getattribute__", out _, out _);

    // 询问元类的实例时值应是真实类对象；外部/动态__class__代理未获该冷反射合同，不能猜测。
    private static bool MetaInstance(object? value)
    {
        if (ForeignOrProxy(value)) throw MetaUnsupported("foreign class identity");
        if (value is PyClass cls)
        {
            if (HasCanonicalMetaclass(cls)) return true;
#if NATIVE_TYPE_FACTORY
            if (cls.PublishedMetaclass is not null) throw MetaUnsupported("user metaclass identity");
#endif
            if (cls.AbcAbstractNames is not null) throw MetaUnsupported("unverified ABC owner");
            return false;
        }
        if (value is PyInstance item && InstanceClassOverride(item.Class)
            || value is PyBaseException { PythonClass: { } exceptionClass } && InstanceClassOverride(exceptionClass)
            || value is PyNativeObject)
            throw MetaUnsupported("unverified instance class protocol");
        return false;
    }

    // 这是真实元类自身的名义子类关系，不是值层isinstance，也不是已有ABC虚边。
    internal static bool MetaSubclass(object? child)
    {
        if (ForeignOrProxy(child)) throw MetaUnsupported("foreign subclass identity");
        if (IsCanonicalMetaclass(child)) return true;
#if NATIVE_TYPE_FACTORY
        if (child is PyClass { PublishedMetaclass: not null }) throw MetaUnsupported("user metaclass identity");
#endif
#if NATIVE_INT_SUBCLASS
        if (child is PyIntSubclass) return false;
#endif
        if (child is PyType or PyClass or PyNativeType or PyTypedDictType) return false;
        throw new PyTypeError("issubclass() arg 1 must be a class");
    }

    internal static bool MetaBuiltinAncestor(PyType type) =>
        ReferenceEquals(type, PyType.Get("type")) || ReferenceEquals(type, PyBaseObject.Type);

    internal static PyNotImplementedError MetaUnsupported(string operation) =>
        new($"ABCMeta {operation} is not supported");
}

public sealed partial class PyClass
{
    // 真实普通类终结完成才允许查询；不是可从Python元数据写入的标志或继承许可。
    internal bool HasCompletedAbcReflection => _ordinaryFinalized && AbcAbstractNames is not null
        && !HasForeignHierarchy && ForeignClass is null && !HasEnumMetadata && !IsNativeRuntimeClass;
}

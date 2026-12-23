// 动态单基类验证：保留原类或Generic alias身份，复杂布局与未知元类协议仍明确拒绝。
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>普通动态基类的能力守卫；不推断跨模块ClassId，不实现任意元类协议。</summary>
public static class PyRuntimeBases
{
    /// <summary>验证真实普通类及完整祖先链，或保留已知Generic alias交给MakeClass解析。</summary>
    /// <param name="value">在类定义处仅求值一次的基类值。</param>
    /// <returns>通过验证的原类对象。</returns>
    public static object Validate(object? value) => Validate(value, allowDataclass: true);

    /// <summary>真实编译延后发布的单基类冷路；不扩大普通实例/任意类型工厂的校验。</summary>
    public static object ValidatePreparedSingleBase(object? value) =>
        PyNativeTextDeclaration.IsPreparedBase(value) ? value! : Validate(value);

    internal static object Validate(object? value, bool allowDataclass)
    {
        if (ReferenceEquals(value, PyType.Get("SyntaxError")) || ReferenceEquals(value, PyType.Get("ParseError")))
            throw PyXmlTreeBuilderErrors.Unsupported("SyntaxError/ParseError user inheritance");
        if (value is PyTypingForm { Name: "NoReturn" }) return PyTypingClassVar.RejectBase(value);
        if (value is PyTypingForm { Name: "ClassVar" } or PyTypingAlias { Name: "ClassVar" })
            return PyTypingClassVar.RejectBase(value);
        if (value is PyTypingGenericAlias) return value;
        if (PyTypingNamedTuple.IsRoot(value)) return value!;
        // 真实原生proxy不可继承；同名用户类不受影响，错误保调用者现场。
        if (ReferenceEquals(value, PyMappingProxy.Type))
            throw PyMappingProxy.Error(new PyTypeError("type 'mappingproxy' is not an acceptable base type"));
        if (ReferenceEquals(value, PySlice.Type))
            throw PySlice.PublicError(new PyTypeError("type 'slice' is not an acceptable base type"));
        // 只许可真实驻留object，不放开任意内建布局或按名称假冒的类。
#if NATIVE_MODULE_SUBCLASS
        if (ReferenceEquals(value, PyModuleIdentity.Root) && PyProvider.Current is null)
            return PyModuleIdentity.Root;
#endif
        if (ReferenceEquals(value, PyBaseObject.Type)) return PyBaseObject.Type;
        if (ReferenceEquals(value, PyType.Get("str")) || ReferenceEquals(value, PyType.Get("list"))
            || ReferenceEquals(value, PyType.Get("dict"))) return value!;
        if (ReferenceEquals(value, PyOrderedDict.Type)) throw PyOrderedDict.Unsupported("inheritance");
        // 来自外部执行域的类型对象（例如 CPython 的 tk.Tk）放行到 MakeClass/终结时由真实元类校验与创建。
        if (value is IPyForeignObject foreign)
        {
            if (!PyForeignClassBridge.IsType(foreign)) throw Unsupported();
            return foreign;
        }
        if (value is not PyClass cls)
            throw Unsupported();
        // 仅定义时遍历；不向实例构造、属性访问等热路径增加守卫。
        // 引用身份集合不调用用户hash/eq，也保证损坏的内部继承环不会挂死。
        var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        for (PyClass? current = cls; current is not null; current = current.BaseClass)
        {
            current.RequireTypingGenericReady();
            PyNamedTupleLayout.GuardBase(current);
            if (current.HasStringLayout) current.RequireStringReady();
            if (current.HasListLayout) current.RequireListReady();
            if (current.HasDictLayout) current.RequireDictReady();
            if (!seen.Add(current) || current.BuiltinBase is not null
                || current.ExceptionFactory is not null || current.HasEnumMetadata
                || (current.DataclassActive && !(allowDataclass && ReferenceEquals(current, cls) && cls.IsPlainDataclassRoot))
                || current.IsNativeRuntimeClass
                || (current.HasForeignHierarchy && current.ForeignClass is null))
                throw Unsupported();
        }
        return cls;
    }

    // 只准备本守卫新建的异常；成功路径不增加调用，保原能力边界与消息。
    private static PyNotImplementedError Unsupported() => (PyNotImplementedError)PyErrors.PrepareRaise(new PyNotImplementedError(
        "runtime bases currently require an ordinary user class; special classes and metaclass protocols are not supported"));
}

public sealed partial class PyClass
{
    // 原生普通类即使没有BuiltinBase也不应通过任意动态继承绕开其专用编译入口。
    internal bool IsNativeRuntimeClass { get; set; }
}

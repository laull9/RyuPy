// 新定义位置普通类的私有namespace事务；不创建CLR类，不借用ambient模块，不修改旧创建路径。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

/// <summary>静态编译的词法类体使用的冷事务入口；成功终结后由编译代码填cell并发布。</summary>
public static partial class PyLexicalClassFactory
{
    private class Frame(string name, PyClass? parent, object? module, string qualname, object?[]? bases = null, IPyForeignObject? foreignBase = null, Dictionary<string, object?>? prepared = null)
    {
        internal readonly string Name = name;
        internal readonly PyClass? Parent = parent;
        internal readonly object?[]? Bases = bases;
        internal readonly IPyForeignObject? ForeignBase = foreignBase;
        internal readonly Dictionary<string, object?> Namespace = prepared ?? new(StringComparer.Ordinal)
        { ["__module__"] = module ?? PyNone.Instance, ["__qualname__"] = qualname };
        // 0正文、1终结中、2完成、3失败；所有失败frame都不能重试成另一个类。
        internal byte Phase;
        // 只记录编译器传入的原始作用域与真实空基类表，不能从可改写的类字典倒推。
        internal string? LocalOrigin;
    }

    // 只有原生词法二基标记类可获得这个私有 frame，不能从公开普通 MI ABI 构造。
    private sealed class DictMarkerFrame(string name, object? module, string qualname, object?[] bases)
        : Frame(name, null, module, qualname, (object?[])bases.Clone());

    private static bool MarkerMetadata(Dictionary<string, object?> items)
    {
        foreach (var key in items.Keys)
            if (key is not ("__module__" or "__qualname__" or "__doc__")) return false;
        return true;
    }

    private static void RequireDictMarker(object?[] bases)
    {
        if (bases is not [var provider, PyClass { BaseClass: null, IsCompletedOrdinaryLexicalBase: true,
                HasMultipleInheritance: false, HasForeignHierarchy: false } marker]
            || !MarkerMetadata(marker.Attributes))
            throw Unsupported("native dictionary marker base");
        if (ReferenceEquals(provider, PyType.Get("dict"))) return;
        if (provider is not PyClass { BaseClass: null, HasDictLayout: true, HasMultipleInheritance: false,
            HasForeignHierarchy: false } cls || !MarkerMetadata(cls.Attributes))
            throw Unsupported("native dictionary provider");
        cls.RequireDictReady();
    }

    private sealed class ForeignFrame(string name, PyClass owner) : Frame(name, null, null, name, prepared: owner.Attributes)
    {
        internal readonly PyClass Owner = owner;
    }

    private static Frame CreateFrame(string name, PyClass? parent, object? module, string qualname, object?[]? bases = null, IPyForeignObject? foreignBase = null, bool initializeMetadata = true)
    {
        bool foreign = foreignBase is not null || parent?.HasForeignHierarchy == true
            || bases is not null && Array.Exists(bases, static value => value is IPyForeignObject || value is PyClass { HasForeignHierarchy: true });
        if (!foreign) return new Frame(name, parent, module, qualname, bases, foreignBase,
            initializeMetadata ? null : new(StringComparer.Ordinal));
        var owner = new PyClass(name) { BaseClass = parent, ForeignBase = foreignBase };
        if (bases is not null) owner.PrepareMultipleBases(bases);

        var result = new ForeignFrame(name, owner);
        PyForeignClassConstruction.Begin(owner);
        if (initializeMetadata)
        {
            try
            {
                NamespaceSet(result, "__module__", module ?? PyNone.Instance);
                NamespaceSet(result, "__qualname__", qualname);
            }
            catch { PyForeignClassConstruction.Abort(owner); throw; }
        }
        return result;
    }

    /// <summary>验证真实base能力并冻结引用；此时只创建namespace，不创建或发布类。</summary>
    public static object Prepare(string name, string qualname, object? module, object?[] bases) =>
        PrepareForMode(name, qualname, module, bases, RuntimeFeature.IsDynamicCodeSupported);

    // 同样初始化元数据并不代表同一种编译来源；普通跨域构造不能被当作字典标记类。
    // 单根槽专门走已有 NamedTuple 私壳，不允许退回普通基、provider 或装饰器。
    private sealed class NamedTupleFrame(string name, PyClass shell)
        : Frame(name, null, null, name, prepared: shell.Attributes)
    {
        internal readonly PyClass Shell = shell;
    }

    /// <summary>按本次词法定义位置的模块和真实基对象准备；类名仍未发布。</summary>
    public static object PrepareNamedTuple(string name, string qualname, object? module, object? root)
    {
        try
        {
            PyClass shell = PyTypingNamedTuple.BeginLexical(name, root, module);
            shell.SetAttr("__qualname__", qualname);
            return new NamedTupleFrame(name, shell);
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    private enum Preparation { Ordinary, Provider, Lexical }

    /// <summary>编译器 LexicalClassPrepare 专用入口。原生词法多基只接受已审计的字典标记布局。</summary>
    public static object PrepareLexical(string name, string qualname, object? module, object?[] bases) =>
        PrepareLexicalForMode(name, qualname, module, bases, RuntimeFeature.IsDynamicCodeSupported);

    internal static object PrepareLexicalForMode(string name, string qualname, object? module, object?[] bases, bool supportsDynamicCode) =>
        PrepareCore(name, qualname, module, bases, supportsDynamicCode, Preparation.Lexical);

    /// <summary>provider 类体先 prepare；元数据由编译前言按 namespace/globals/builtins 顺序初始化。</summary>
    public static object Begin(string name, string qualname, object?[] bases) =>
        PrepareCore(name, qualname, null, bases, RuntimeFeature.IsDynamicCodeSupported, Preparation.Provider);

    internal static object PrepareForMode(string name, string qualname, object? module, object?[] bases, bool supportsDynamicCode) =>
        PrepareCore(name, qualname, module, bases, supportsDynamicCode, Preparation.Ordinary);

    private static object PrepareCore(string name, string qualname, object? module, object?[] bases, bool supportsDynamicCode, Preparation operation)
    {
        bool initializeMetadata = operation != Preparation.Provider;
        try
        {
            if (bases.Length > 1 || bases.Length == 1 && (PyClass.HasDictProvider(bases[0])
                || bases[0] is PyClass { HasMultipleInheritance: true }))
            {
                // 先按入口分流，再核实真实二基；即便安装了 bridge 也不允许原生词法多基回退。
                if (operation == Preparation.Lexical && !supportsDynamicCode && bases.Length > 1)
                {
                    RequireDictMarker(bases);
                    return new DictMarkerFrame(name, module, qualname, bases);
                }
                bool foreignMi = Array.Exists(bases, static value => value is IPyForeignObject || value is PyClass { HasForeignHierarchy: true });
                if (!foreignMi && !supportsDynamicCode)
                    throw Unsupported("MI or native-layout C3 without dynamic code support");
                // 私有frame冻结原引用；已知layout冲突及C3错误保留到正文后的Finish。
                bool dict = !foreignMi && Array.Exists(bases, PyClass.HasDictProvider);
                foreach (object? value in bases)
                    if (foreignMi)
                    {
                        if (ReferenceEquals(value, PyBaseObject.Type)) continue;
                        if (value is IPyForeignObject f)
                        {
                            if (!PyForeignClassBridge.IsType(f)) throw Unsupported("non-ordinary base or metaclass protocol");
                            continue;
                        }
                        if (value is PyClass c) { ValidateAncestors(c, allowSetter: false); continue; }
                        throw Unsupported("non-ordinary base");
                    }
                    else if (dict) PyClass.ValidateDictC3Base(value);
                    else if (!ReferenceEquals(value, PyBaseObject.Type))
                        ValidateAncestors(value as PyClass ?? throw Unsupported("non-ordinary base"));
                return CreateFrame(name, null, module, qualname, (object?[])bases.Clone(), initializeMetadata: initializeMetadata);
            }
            if (bases.Length == 1 && bases[0] is IPyForeignObject foreignBase)
            {
                if (!PyForeignClassBridge.IsType(foreignBase)) throw Unsupported("non-ordinary base or metaclass protocol");
                return CreateFrame(name, null, module, qualname, foreignBase: foreignBase, initializeMetadata: initializeMetadata);
            }
            PyClass? parent = null;
            if (bases.Length == 1 && !ReferenceEquals(bases[0], PyBaseObject.Type))
            {
                parent = bases[0] as PyClass ?? throw Unsupported("non-ordinary base or metaclass protocol");
                if (parent.HasMultipleInheritance) throw Unsupported("MI at lexical definition positions");
                ValidateAncestors(parent);
            }
            var frame = CreateFrame(name, parent, module, qualname, initializeMetadata: initializeMetadata);
            if (initializeMetadata && bases.Length == 0 && qualname.EndsWith(".<locals>." + name, StringComparison.Ordinal))
                frame.LocalOrigin = qualname;
            return frame;
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    /// <summary>只判断本次定义的原始namespace，None仍是真实绑定。</summary>
    public static bool NamespaceContains(object frame, string name)
    {
        Frame current = Open(frame);
#if NATIVE_TYPE_FACTORY
        if (current is OwnedFrame owned) return owned.Fields.Contains(name);
#endif
        return current is ForeignFrame foreign && PyForeignClassConstruction.TryGet(foreign.Owner, out IPyForeignClassDefinition definition)
            ? definition.Contains(name) : current.Namespace.ContainsKey(name);
    }

    /// <summary>读取原始namespace，不走继承或描述符；缺名由编译代码选择回退或报错。</summary>
    public static object? NamespaceGet(object frame, string name)
    {
        Frame current = Open(frame);
#if NATIVE_TYPE_FACTORY
        if (current is OwnedFrame owned)
            return owned.Fields.TryGet(name, out var item) ? item
                : throw (PyBaseException)PyErrors.PrepareRaise(new PyNameError($"name '{name}' is not defined"));
#endif
        if (current is ForeignFrame foreign && PyForeignClassConstruction.TryGet(foreign.Owner, out IPyForeignClassDefinition definition)) return definition.Get(name);
        return current.Namespace.TryGetValue(name, out object? value) ? value
            : throw (PyBaseException)PyErrors.PrepareRaise(new PyNameError($"name '{name}' is not defined"));
    }

    /// <summary>正文写入只记录值，hook和descriptor能力在Finish统一检查。</summary>
    public static void NamespaceSet(object frame, string name, object? value)
    {
        Frame current = Open(frame);
#if NATIVE_TYPE_FACTORY
        if (current is OwnedFrame owned) { owned.Fields.Set(name, value); return; }
#endif
        if (current is NamedTupleFrame && (name != "__annotations__" || value is not PyDict))
            throw (PyBaseException)PyErrors.PrepareRaise(Unsupported("non-annotation write to a lexical NamedTuple"));
        if (current is ForeignFrame foreign) foreign.Owner.SetAttr(name, value);
        else current.Namespace[name] = value;
    }

    /// <summary>透明类体清理；失败 frame 不可重试，普通已完成类不改变状态。</summary>
    public static void Abort(object frame)
    {
        if (frame is ForeignFrame foreign) { foreign.Phase = 3; PyForeignClassConstruction.Abort(foreign.Owner); }
        else if (frame is Frame ordinary) ordinary.Phase = 3;
        else if (frame is PyClass owner) PyForeignClassConstruction.Abort(owner);
    }

    /// <summary>正文成功之后重查完整父链和最终namespace，然后创建真实普通类。</summary>
    public static object Finish(object frame)
    {
        Frame current = Open(frame);
        current.Phase = 1;
        try
        {
#if NATIVE_TYPE_FACTORY
            if (current is OwnedFrame owned)
            {
                var cls = PyClass.BuildOwnedType(owned.Meta, owned.Name, owned.Declared, owned.Fields, owned.DefinitionCell);
                current.Phase = 2;
                return cls;
            }
#endif
            if (current is NamedTupleFrame record)
            {
                if (!PyTypingNamedTuple.TryFinishDefinition(record.Shell))
                    throw Unsupported("invalid NamedTuple namespace");
                current.Phase = 2;
                return record.Shell; // 不能为 tuple 布局启用普通词法类族。
            }
            PyClass result;
            if (current is ForeignFrame foreign)
            {
                ValidateNamespace(current.Namespace, allowCached: false);
                result = foreign.Owner;
                result.FinalizeOrdinaryConstruction();
            }
            else if (current is DictMarkerFrame { Bases: { } pairBases })
            {
                RequireDictMarker(pairBases);
                if (!MarkerMetadata(current.Namespace)) throw Unsupported("native dictionary marker body");
                result = new PyClass(current.Name);
                result.PrepareMultipleBases(pairBases);
                foreach (var pair in current.Namespace) result.Attributes[pair.Key] = pair.Value;
                result.FinalizeOrdinaryConstruction();
            }
            else if (current.Bases is { } bases)
            {
                result = (PyClass)PyOps.PrepareOrdinaryMiClass(current.Name, bases);
                foreach (var pair in current.Namespace) result.Attributes[pair.Key] = pair.Value;
                result.FinalizeOrdinaryConstruction();
            }
            else if (current.ForeignBase is { } foreignBase)
            {
                ValidateNamespace(current.Namespace, allowCached: false);
                result = new PyClass(current.Name) { ForeignBase = foreignBase };
                foreach (var pair in current.Namespace) result.Attributes[pair.Key] = pair.Value;
                result.FinalizeOrdinaryConstruction();
            }
            else
            {
                ValidateAncestors(current.Parent);
                ValidateNamespace(current.Namespace);
                result = new PyClass(current.Name) { BaseClass = current.Parent };
                foreach (var pair in current.Namespace) result.Attributes[pair.Key] = pair.Value;
                result.FinalizeOrdinaryConstruction();
            }
            result.EnableLexicalFactoryFamily();
            if (current.LocalOrigin is string origin) result.RememberLocalDataclassOrigin(origin);
            current.Phase = 2;
            return result;
        }
        catch (PyBaseException error)
        {
            Abort(current);
            throw (PyBaseException)PyErrors.PrepareRaise(error);
        }
    }

    private static Frame Open(object value)
    {
        if (value is not Frame { Phase: 0 } frame)
            throw (PyBaseException)PyErrors.PrepareRaise(Unsupported("inactive definition namespace"));
#if NATIVE_TYPE_FACTORY
        if (frame is OwnedFrame owned && !ReferenceEquals(PyTraceback.CallerSource(1).Origin, owned.Origin))
            throw Unsupported("definition owner mismatch");
#endif
        return frame;
    }

    internal static void ValidateDefinition(PyClass cls)
    {
        try
        {
            if (cls.HasDictC3Layout) { cls.ValidateDictC3Family(); return; }
            if (!cls.HasOrdinaryLexicalLayout) throw Unsupported("special-layout definition");
            foreach (PyClass ancestor in cls.MroClasses())
                if (!ReferenceEquals(ancestor, cls)) ValidateAncestors(ancestor);
            ValidateNamespace(cls.Attributes, cls);
            if (cls.HasMultipleInheritance) cls.ValidateMiStructuralMetadata();
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    internal static void ValidateFamily(PyClass cls, bool allowSetter = true)
    {
        try
        {
            if (cls.HasDictC3Layout) { cls.RequireDictReady(); cls.ValidateDictC3Family(); return; }
            // 只能消费这个已装饰的叶；用作基类仍必须走未放宽的 ValidateAncestors。
            if (cls.IsSealedLocalDataclass) { ValidateNamespace(cls.Attributes, cls); return; }
            ValidateAncestors(cls, allowSetter: allowSetter);
            if (cls.HasMultipleInheritance) cls.ValidateMiStructuralMetadata();
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    // 仅dict混合域消费祖先的冻结存储事实；旧普通词法域保留原namespace准入。
    internal static void ValidateDictC3Ancestor(PyClass cls)
    {
        try
        {
            ValidateAncestors(cls, frozenSlotMetadata: true);
            if (cls.HasMultipleInheritance) cls.ValidateMiStructuralMetadata();
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }

    private static void ValidateAncestors(PyClass? parent, bool frozenSlotMetadata = false, bool allowSetter = true)
    {
        var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        if (parent is null) return;
        foreach (PyClass current in parent.MroClasses())
        {
            if (!seen.Add(current) || !current.IsCompletedOrdinaryLexicalBase)
                throw Unsupported("unfinished or special-layout ancestor");
            ValidateNamespace(current.Attributes, current, frozenSlotMetadata, allowSetter: allowSetter);
        }
    }

    private static void ValidateNamespace(Dictionary<string, object?> attributes, PyClass? cls = null, bool frozenSlotMetadata = false, bool allowCached = true, bool allowSetter = true)
    {
        foreach (var pair in attributes)
        {
            if (pair.Key == "__slots__" && frozenSlotMetadata && cls?.IsCompletedOrdinaryLexicalBase == true) continue;
            // 不搬用dict槽禁令：普通类已有数值/容器方法仍保留。__class__只是普通属性。
            if (pair.Key == "__slots__" && (cls?.AllowsSlotsNamespace(pair.Value) ?? PyClass.EmptySlots(pair.Value))) continue;
            if (pair.Value is PyInstanceSlotDescriptor slot && cls?.AllowsSlotDescriptor(pair.Key, slot) == true) continue;
            if (pair.Key is "__slots__" or "__init_subclass__" or "__class_getitem__"
                or "__mro_entries__" or "__prepare__" or "__set_name__" or "__classcell__"
                or "__getattribute__" or "__setattr__" or "__delattr__")
                throw Unsupported($"class protocol {pair.Key}");
            if (pair.Value is PyProperty or PyStaticMethod or PyClassMethod) continue;
            if (allowCached && !frozenSlotMetadata && pair.Value is PyCachedProperty) continue;
            // 只有普通声明或已冻结为真实字典/固定槽的类族能执行 setter。不得让旧数组实例后置切换布局。
            if (allowSetter && allowCached && !frozenSlotMetadata
                && (cls is null || cls.HasOrdinaryLexicalLayout && !cls.HasForeignHierarchy
                    && (!cls.IsCompletedOrdinaryLexicalBase || cls.HasSlotLayout))
                && PySetterDescriptor.Supports(pair.Value)) continue;
            if (pair.Value is IPyNativeDescriptor || HasDescriptorProtocol(pair.Value))
                throw Unsupported("custom descriptor");
        }
    }

    private static bool HasDescriptorProtocol(object? value)
    {
        PyClass? type = value switch
        {
            PyInstance instance => instance.Class,
            PyNamedTupleInstance tuple => tuple.Class,
            PyBaseException error => error.PythonClass,
            _ => null,
        };
        var seen = new HashSet<PyClass>(ReferenceEqualityComparer.Instance);
        if (type is null) return false;
        foreach (PyClass current in type.MroClasses())
        {
            if (!seen.Add(current)) throw Unsupported("cyclic descriptor type");
            foreach (string name in new[] { "__get__", "__set__", "__delete__", "__set_name__" })
                if (current.Attributes.ContainsKey(name)) return true;
        }
        return false;
    }

    private static PyNotImplementedError Unsupported(string detail) =>
        new($"lexical class factory does not support {detail}");
}

public sealed partial class PyClass
{
    // 普通完成事实来自现有终结协议；既有类不新增守卫或改变布局。
    internal bool IsCompletedOrdinaryLexicalBase =>
#if NATIVE_TYPE_FACTORY
        !IsPublishedType &&
#endif
        _ordinaryFinalized && HasOrdinaryLexicalLayout;
    internal bool HasOrdinaryLexicalLayout => BuiltinBase is null && ExceptionFactory is null
        && !HasStringLayout && !HasListLayout && !HasDictLayout && NamedTupleLayout is null
        && !HasEnumMetadata && !DataclassActive && !IsNativeRuntimeClass
        && !IsTypingGenericFamily && !IsTypingIoFamily;
}

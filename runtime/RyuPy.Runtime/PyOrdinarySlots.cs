// 普通空slots与认证原生固定槽共用冻结布局；特殊布局不借此获得普通存储能力。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    private bool _slotLayoutReady;
    private string[]? _nativeSlots;
    private readonly Dictionary<string, PyInstanceSlotDescriptor> _nativeSlotDescriptors = new(StringComparer.Ordinal);
    private readonly Dictionary<string, PyClass> _fixedSlotOwners = new(StringComparer.Ordinal);
    // 三参 type 的普通实例也要求真实可变 __dict__，但不伪造 __slots__ 声明。
    internal bool MaterializeTypeDictionary { get; init; }
    // 编译器已选该普通实例布局；只在实际类对象的冷终结前设定。
    private bool MaterializeReflectedDictionary { get; set; }
    internal void RequestReflectedInstanceDictionary()
    {
        if (_ordinaryFinalized || _slotLayoutReady || HasMultipleInheritance ||
            !HasOrdinaryLexicalLayout || HasForeignHierarchy || Template is not null)
            throw new PyNotImplementedError("reflected ordinary instance dictionary requires a new ordinary class");
        foreach (var actual in MroClasses())
        {
            if (!actual.HasOrdinaryLexicalLayout || actual.HasForeignHierarchy || actual.HasMultipleInheritance ||
                actual.Template is not null || actual.Attributes.ContainsKey("__slots__") ||
                actual.Attributes.ContainsKey("__dict__") || actual.Attributes.ContainsKey("__class__") ||
                actual.Attributes.ContainsKey("__getattribute__") || actual.Attributes.ContainsKey("__getattr__") ||
                actual.Attributes.ContainsKey("__setattr__") || actual.Attributes.ContainsKey("__delattr__") ||
                actual.Attributes.ContainsKey("__new__") || actual.Attributes.ContainsKey("__init_subclass__") ||
                actual.Attributes.ContainsKey("__weakref__"))
                throw new PyNotImplementedError("reflected dictionary is not available for this instance layout");
        }
        PyLexicalClassFactory.ValidateDefinition(this);
        MaterializeReflectedDictionary = true;
    }
    internal bool HasSlotLayout { get; private set; }
    internal bool HasInstanceDictionary { get; private set; } = true;

    internal void ConfigureNativeSlots(string[] names)
    {
        if (_slotLayoutReady || _nativeSlots is not null) throw new PyNotImplementedError("slot layout already configured");
        var unique = new HashSet<string>(StringComparer.Ordinal);
        foreach (string name in names)
            if (name is "__dict__" or "__weakref__" || !unique.Add(name))
                throw new PyTypeError("invalid native slot name");
        _nativeSlots = (string[])names.Clone();
        foreach (string name in names)
        {
            var descriptor = new PyInstanceSlotDescriptor(this, name);
            _nativeSlotDescriptors[name] = descriptor;
            Attributes[name] = descriptor;
        }
        Attributes["__slots__"] = new PyTuple(Array.ConvertAll(names, name => (object?)name));
    }

    internal static bool EmptySlots(object? value) => value is PyTuple { Items.Length: 0 } or PyList { Items.Count: 0 };
    internal bool AllowsSlotsNamespace(object? value)
    {
        // 仅真实slots族允许冻结后的元数据改绑；旧普通父类保留S1能力验证边界。
        if (_slotLayoutReady && HasSlotLayout || EmptySlots(value)) return true;
        if (_nativeSlots is null || value is not PyTuple tuple || tuple.Items.Length != _nativeSlots.Length) return false;
        for (int i = 0; i < _nativeSlots.Length; i++)
            if (tuple.Items[i] is not string name || name != _nativeSlots[i]) return false;
        return true;
    }
    internal bool AllowsSlotDescriptor(string name, PyInstanceSlotDescriptor descriptor) =>
        name == descriptor.Name && descriptor.Owner.OwnsNativeDescriptor(descriptor) && IsSubclassOf(descriptor.Owner);
    internal bool OwnsNativeDescriptor(PyInstanceSlotDescriptor descriptor) =>
        _nativeSlotDescriptors.TryGetValue(descriptor.Name, out var known) && ReferenceEquals(known, descriptor);

    private bool FinalizeSlotLayout()
    {
        if (_slotLayoutReady || !HasOrdinaryLexicalLayout) return false;
        bool own = Attributes.TryGetValue("__slots__", out object? declaration);
        if (own && !AllowsSlotsNamespace(declaration)) throw new PyNotImplementedError("nonempty user __slots__ is not supported");
        bool inherited = false, dictionary = false;
        var parents = new List<PyClass>();
        if (_miBasesTuple is not null)
        {
            foreach (object? value in _miBasesTuple.Items) if (value is PyClass parent) parents.Add(parent);
        }
        else if (BaseClass is not null) parents.Add(BaseClass);
        foreach (PyClass parent in parents)
        {
            inherited |= parent.HasSlotLayout;
            dictionary |= parent.HasInstanceDictionary;
            foreach (var pair in parent._fixedSlotOwners)
            {
                foreach (PyClass prior in _fixedSlotOwners.Values)
                    if (!prior.IsSubclassOf(pair.Value) && !pair.Value.IsSubclassOf(prior))
                        throw new PyTypeError("multiple bases have instance lay-out conflict");
                if (_fixedSlotOwners.TryGetValue(pair.Key, out PyClass? priorOwner) && !ReferenceEquals(priorOwner, pair.Value))
                    throw new PyTypeError("multiple bases have instance lay-out conflict");
                _fixedSlotOwners[pair.Key] = pair.Value;
            }
        }
        // 仅此类及派生链复用既有真实字典布局，避免数组槽和 __dict__ 分裂；只命名最终自有项。
        bool cached = false, setter = false;
        foreach (var pair in Attributes)
        {
            if (PySetterDescriptor.Supports(pair.Value)) setter = true;
            if (pair.Value is not PyCachedProperty descriptor) continue;
            descriptor.SetName(pair.Key);
            cached = true;
        }
        // 只写描述符的回调可以直接修改实例字典；空 slots 本身不因此获得字典。
        HasSlotLayout = own || inherited || cached || setter || MaterializeTypeDictionary || MaterializeReflectedDictionary;
        if (HasSlotLayout)
        {
            if (Attributes.ContainsKey("__dict__")) throw new PyNotImplementedError("slot class __dict__ override is not supported");
            HasInstanceDictionary = !own || dictionary;
            if (_nativeSlots is not null)
                foreach (string name in _nativeSlots)
                {
                    if (_fixedSlotOwners.ContainsKey(name)) throw new PyTypeError("duplicate native storage slot");
                    _fixedSlotOwners[name] = this;
                }
            foreach (string name in _fixedSlotOwners.Keys) GetOrAddInstanceSlot(name);
        }
        _slotLayoutReady = true;
        FreezeReflectedDictionaryOnlyLayout(parents, own, cached, setter);
        if (_pendingLinkedSetters is not null || parents.Exists(static parent => parent._linkedMixedDictionaryProtected))
        {
            FreezeLinkedMixedDictionaryLayout(parents, own, cached, setter);
            if (!HasLinkedMixedDictionaryLayout)
                throw new PyNotImplementedError("linked mixed dictionary requires an exact frozen setter and cache layout");
        }
        else FreezeLinkedCachedDictionaryOnlyLayout(parents, own, cached, setter);
        return setter;
    }

    private void GuardSlotClassMutation(string name, object? replacement = null)
    {
        if (IsNativeRuntimeClass) PyNativeTextDeclaration.GuardMutation(this, name, replacement);
#if NATIVE_MODULE_SUBCLASS
        if (HasModuleLayout) CheckModuleMember(name, replacement);
#endif
        // 已经创建的数组实例和未参与词法能力守卫的旧布局不接受后置 setter，防止赋值静默绕过回调。
        if (_slotLayoutReady && (!HasSlotLayout || !IsLexicalFactoryFamily) && PySetterDescriptor.Supports(replacement))
            throw new PyNotImplementedError("late setter descriptor requires a guarded instance layout");
        // 不支持的后置钩子绝不能变成表面改绑成功、实例仍走旧协议的静默错误。
        if (_slotLayoutReady && MaterializeReflectedDictionary && name is ("__class__" or "__getattribute__" or "__getattr__" or "__setattr__" or "__delattr__" or "__new__" or "__init_subclass__" or "__weakref__"))
            throw new PyNotImplementedError("reflected instance layout protocol mutation is not supported");
        if (_linkedReflectedDictionaryProtected && (BreaksReflectedDictionaryProtocol(name)
            || replacement is IPyNativeDescriptor || PySetterDescriptor.Supports(replacement)))
            throw new PyNotImplementedError("linked reflected dictionary layout protocol mutation is not supported");
        if (_linkedCachedDictionaryProtected && (BreaksReflectedDictionaryProtocol(name)
            || replacement is IPyNativeDescriptor && !OwnsFrozenCachedProperty(name, replacement)
            || PySetterDescriptor.Supports(replacement)))
            throw new PyNotImplementedError("linked cached dictionary layout protocol mutation is not supported");
        if (_linkedMixedDictionaryProtected && (BreaksReflectedDictionaryProtocol(name)
            || replacement is IPyNativeDescriptor && !OwnsMixedCachedProperty(name, replacement)
            || PySetterDescriptor.Supports(replacement) && !OwnsMixedSetter(name, replacement)))
            throw new PyNotImplementedError("linked mixed dictionary layout protocol mutation is not supported");
        if (MaterializeTypeDictionary && UnsupportedDataclassHook(name))
            throw new PyNotImplementedError("dynamic type protocol mutation is not supported");
        if ((DataclassSlotsReplacement || InheritsSlotDataclass) && UnsupportedDataclassHook(name))
            throw new PyNotImplementedError("slots dataclass protocol mutation is not supported");
        if (HasSlotLayout && name == "__dict__") throw new PyNotImplementedError("slot class __dict__ mutation is not supported");
    }
}

// 名称经实际接收者布局映射到数组下标；继承时不复用父类数值索引。
internal sealed class PyInstanceSlotDescriptor(PyClass owner, string name) : PyNativeObject, IPyNativeDataDescriptor
{
    internal PyClass Owner => owner;
    internal string Name => name;
    public override string TypeName => "member_descriptor";
    public object? Bind(PyClass definingClass, object? self) => self is null or PyNone ? this : Read(self);
    private PyInstance Receiver(object? self) => self is PyInstance instance && instance.Class.IsSubclassOf(owner)
        ? instance : throw new PyTypeError($"descriptor '{name}' for '{owner.Name}' objects does not apply to this object");
    internal object? Read(object? self)
    {
        PyInstance instance = Receiver(self);
        if (instance.Class.TryGetInstanceSlot(name, out int slot) && instance.TryGetSlot(slot, out object? value)) return value;
        throw new PyAttributeError($"'{instance.Class.Name}' object has no attribute '{name}'");
    }
    internal void Write(object? self, object? value)
    {
        PyInstance instance = Receiver(self);
        instance.SetSlot(instance.Class.GetOrAddInstanceSlot(name), value);
    }
    internal void Delete(object? self)
    {
        PyInstance instance = Receiver(self);
        if (!instance.Class.TryGetInstanceSlot(name, out int slot) || !instance.IsSlotSet(slot))
            throw new PyAttributeError($"'{instance.Class.Name}' object has no attribute '{name}'");
        instance.ClearSlot(slot);
    }
    public override object? GetAttr(string attribute) => attribute switch
    {
        "__name__" => name, "__objclass__" => owner,
        "__get__" or "__set__" or "__delete__" => new Accessor(this, attribute),
        _ => throw Missing(attribute),
    };
    private sealed class Accessor(PyInstanceSlotDescriptor descriptor, string operation) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "method-wrapper";
        public override object? GetAttr(string attribute) => attribute == "__name__" ? operation : throw Missing(attribute);
        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            int count = operation == "__set__" ? 2 : 1;
            if (names.Length != 0 || args.Length < count || args.Length > (operation == "__get__" ? 2 : count))
                throw new PyTypeError("invalid slot descriptor arguments");
            if (operation == "__get__")
            {
                if (args[0] is null or PyNone)
                    return args.Length == 2 && args[1] is not null and not PyNone ? descriptor : throw new PyTypeError("__get__(None, None) is invalid");
                return descriptor.Read(args[0]);
            }
            if (operation == "__set__") descriptor.Write(args[0], args[1]); else descriptor.Delete(args[0]);
            return PyNone.Instance;
        }
    }
}

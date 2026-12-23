// 真实单继承的只读原生布局。拥有者来自内部声明，不通过短名、模块属性或 ABC 判断。
#if NATIVE_TYPE_OWNERS
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;

internal sealed class PyPhysicalType
{
    private readonly PyNativeType _type;
    private readonly PyPhysicalType? _parent;
    private readonly Dictionary<string, PyOwnerMember> _own = new(StringComparer.Ordinal);
    private readonly PyTuple _bases, _mro;

    internal PyPhysicalType(PyNativeType type, PyNativeType? parent, PyOwnerMember[] members,
        Dictionary<string, object?> fields)
    {
        _type = type;
        _parent = parent is null ? null : parent.Physical ?? throw new InvalidOperationException("unsealed parent");
        if (_parent?.Contains(type) == true) throw new InvalidOperationException("cyclic physical type");
        _bases = new PyTuple([(object?)parent ?? PyBaseObject.Type]);
        _mro = new PyTuple(_parent is null ? [type, PyBaseObject.Type] : [type, .. _parent._mro.Items]);
        foreach (var member in members)
        {
            if (!ReferenceEquals(member.Owner, type) || fields.ContainsKey(member.Name)
                || !_own.TryAdd(member.Name, member))
                throw new InvalidOperationException("invalid native member owner");
        }
    }

    internal bool Contains(PyNativeType candidate)
    {
        for (var node = this; node is not null; node = node._parent)
            if (ReferenceEquals(node._type, candidate)) return true;
        return false;
    }

    internal bool TryGet(string name, object? instance, out object? result)
    {
        if (instance is null)
        {
            switch (name)
            {
                case "__base__": result = _bases.Items[0]; return true;
                case "__bases__": result = _bases; return true;
                case "__mro__": result = _mro; return true;
                case "__class__": result = PyType.Get("type"); return true;
                // 尚无完整自有字典，不返回继承项或合成声明的快照。
                case "__dict__": case "mro": throw new PyNotImplementedError("native class enumeration is not supported");
            }
        }
        for (var node = this; node is not null; node = node._parent)
            if (node._own.TryGetValue(name, out var member))
            {
                result = member.Resolve(_type, instance);
                return true;
            }
        result = null;
        return false;
    }
}

internal abstract class PyOwnerMember(PyNativeType owner, string name) : PyNativeObject
{
    internal PyNativeType Owner => owner;
    internal string Name => name;
    internal abstract object Resolve(PyNativeType access, object? receiver);
    internal string FullOwner => $"{Owner.Module}.{Owner.Name}";
    internal object Check(object? receiver)
    {
        if (receiver is null or PyNone || !Owner.Accepts(receiver)
            || PyObject.TypeOf(receiver) is not PyNativeType type || type.Physical?.Contains(Owner) != true)
            throw new PyTypeError($"descriptor '{Name}' for '{FullOwner}' objects doesn't apply to a '{PyRepr.TypeName(receiver)}' object");
        return receiver;
    }

    public override object? GetAttr(string attribute) => attribute switch
    {
        "__name__" => Name,
        "__qualname__" => Owner.Name + "." + Name,
        "__objclass__" => Owner,
        "__class__" => PyType.Get(TypeName),
        "__get__" => new Access(this, attribute),
        "__set__" or "__delete__" when this is PyOwnerField => new Access(this, attribute),
        _ => throw Missing(attribute),
    };

    private sealed class Access(PyOwnerMember descriptor, string operation) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "method-wrapper";
        public override object? GetAttr(string key) => key switch
        {
            "__name__" => operation, "__self__" => descriptor, _ => throw Missing(key)
        };
        public object Invoke(object?[] args, string[] names, object?[] values)
        {
            if (names.Length != 0 || args.Length is not (1 or 2))
                throw new PyTypeError("invalid descriptor arguments");
            if (operation != "__get__")
            {
                if (args.Length != (operation == "__set__" ? 2 : 1))
                    throw new PyTypeError("invalid descriptor arguments");
                descriptor.Check(args[0]);
                throw new PyAttributeError($"attribute '{descriptor.Name}' of '{descriptor.FullOwner}' objects is not writable");
            }
            if (args[0] is null or PyNone)
                return args.Length == 2 && args[1] is not (null or PyNone) ? descriptor
                    : throw new PyTypeError("__get__(None, None) is invalid");
            return descriptor.Resolve(descriptor.Owner, args[0]);
        }
    }
}

internal sealed class PyOwnerField(PyNativeType owner, string name, Func<object, object> read)
    : PyOwnerMember(owner, name)
{
    public override string TypeName => "getset_descriptor";
    public override string PythonRepr() => $"<attribute '{Name}' of '{FullOwner}' objects>";
    internal override object Resolve(PyNativeType access, object? receiver) =>
        receiver is null ? this : read(Check(receiver));
}

internal delegate object? PyOwnerCall(object receiver, object?[] args, string[] names, object?[] values);

internal sealed class PyOwnerMethod(PyNativeType owner, string name, PyOwnerCall operation)
    : PyOwnerMember(owner, name), IPyNativeCallable
{
    public override string TypeName => "method_descriptor";
    public override string PythonRepr() => $"<method '{Name}' of '{FullOwner}' objects>";
    internal override object Resolve(PyNativeType access, object? receiver) =>
        receiver is null ? this : new PyOwnerBound(Owner, Name, Check(receiver), operation);

    public object? Invoke(object?[] args, string[] names, object?[] values)
    {
        if (args.Length == 0) throw new PyTypeError($"unbound method {FullOwner}.{Name}() needs an argument");
        return operation(Check(args[0]), args[1..], names, values);
    }
}

// 类方法只从注册表绑定到真实访问类型；原始类方法反射在本阶段不可见。
internal sealed class PyOwnerFactory(PyNativeType owner, string name, PyOwnerCall operation)
    : PyOwnerMember(owner, name)
{
    public override string TypeName => "classmethod_descriptor";
    internal override object Resolve(PyNativeType access, object? receiver)
    {
        if (access.Physical?.Contains(Owner) != true) throw new PyTypeError("invalid class receiver");
        return new PyOwnerBound(access, Name, access, operation);
    }
}

internal sealed class PyOwnerBound(PyNativeType access, string name, object self, PyOwnerCall operation)
    : PyNativeObject, IPyNativeCallable
{
    public override string TypeName => "builtin_function_or_method";
    public override object? GetAttr(string key) => key switch
    {
        "__self__" => self, "__name__" => name, "__class__" => PyType.Get(TypeName),
        "__qualname__" => access.Name + "." + name, _ => throw Missing(key),
    };
    public override string PythonRepr() => throw new PyNotImplementedError("native bound method address is not supported");
    public object? Invoke(object?[] args, string[] names, object?[] values) => operation(self, args, names, values);
}
#endif

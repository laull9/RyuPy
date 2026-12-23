// 隔离冷核心：只有被证明的同域类体/函数能提交。不是公开的 type(name, bases, ns)
// 或通用元类入口；编译器必须另行证明类语句、装饰器及绑定时序。
#if NATIVE_TYPE_FACTORY
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    // 结构身份独立于布局。普通类今后可接同一发布点，但必须先提供真实的隐式描述符。
    // 保存真实有序自有项，不能从继承查找、字符串名、__module__ 或旧数组槽重建它。
    private sealed class PublishedType(CompiledCodeSource owner, bool meta, PyClass? metaclass,
        PyTuple bases, PyTuple mro, PyDict fields)
    {
        internal readonly CompiledCodeSource Owner = owner;
        internal readonly bool Meta = meta;
        internal readonly PyClass? Metaclass = metaclass;
        internal readonly PyTuple Bases = bases;
        internal readonly PyTuple Mro = mro;
        internal readonly PyDict Fields = fields;
        internal readonly ModuleExecutionSource? Execution = PyTraceback.CallerSource(1).Origin as ModuleExecutionSource
            ?? metaclass?._publishedType?.Execution;
        internal object?[]? DefinitionCell;
        internal bool Ready;
        internal bool Failed;
    }

    private PublishedType? _publishedType;
    internal bool IsPublishedType => _publishedType is not null;
    internal bool IsTypeSubclass => _publishedType?.Meta == true;
    internal PyClass? PublishedMetaclass => _publishedType?.Metaclass;

    private static PyNotImplementedError FactoryUnsupported(string what) =>
        new($"native type factory does not support {what}");

    internal static CompiledCodeSource FactoryCaller()
    {
        var caller = PyTraceback.CallerSource(1);
        if (PyProvider.Current is not null || PyForeignClassBridge.Current is not null
            || caller.Code is not { LexicalStaticV1: true, IsInstance: false } source
            || !ReferenceEquals(caller.Environment, source)
            || caller.Origin is not (ModuleExecutionSource or PyFunction or PySignature))
            throw FactoryUnsupported("this execution domain");
        return source;
    }

    private PublishedType RequirePublished(bool duringInit = false)
    {
        if (_publishedType is not { Failed: false } state || !(duringInit || state.Ready)
            || !ReferenceEquals(state.Owner, FactoryCaller())
            || (PyTraceback.CallerSource(1).Origin is ModuleExecutionSource active && !ReferenceEquals(state.Execution, active)))
            throw FactoryUnsupported("unpublished or foreign class");
        return state;
    }

    private static bool DataField(object? value) =>
        value is null or PyNone or bool or int or long or double or string or PyList or PyDict or PyTuple;

    // 复制方法必须保留原 cell 与原函数身份。同形闭包、不同签发点
    // 或不同代的 cell 都不构成新类接收该方法的凭据。
    private static bool MethodCell(PyFunction fn, object?[]? fresh, bool meta,
        ModuleExecutionSource? execution)
    {
        if (fn.Env is null) return !fn.UsesSuper;
        if (meta || fn.Env is not [object?[] cell] || cell.Length != 1) return false;
        if (ReferenceEquals(cell, fresh)) return cell[0] is PyUnbound;
        if (cell[0] is not PyClass original || execution is null) return false;
        var proof = original.RequirePublished();
        if (proof.Meta || !ReferenceEquals(proof.DefinitionCell, cell)
            || !ReferenceEquals(proof.Execution, execution)) return false;
        foreach (var (_, field) in proof.Fields.Entries())
            if (ReferenceEquals(field, fn)) return true;
        return false;
    }

    private static void CheckField(CompiledCodeSource source, string key, object? value, bool meta,
        object?[]? fresh, ModuleExecutionSource? execution)
    {
        if (key == "__qualname__" && value is not string)
            throw new PyTypeError($"type __qualname__ must be a str, not {PyRepr.TypeName(value)}");
        if (key is "__module__" or "__qualname__" && value is string) return;
        if (key == "__doc__" && value is null or PyNone or string) return;
        if (!meta && key == "__slots__" && value is PyTuple { Length: 0 } t && t.GetType() == typeof(PyTuple)) return;
        bool method = value is PyFunction fn && fn.Body.Target is null
            && ReferenceEquals(PyFunctionDefinition.Source(fn.Signature), source)
            && MethodCell(fn, fresh, meta, execution);
        if (key is "__init__" or "__call__" && method) return;
        if (!key.StartsWith("__", StringComparison.Ordinal) && (method || DataField(value))) return;
        throw FactoryUnsupported("class member " + key);
    }

    // 语句头在正文前验基，不把无显式基的 () 过早改成 (object,)。
    internal static object SelectFactory(PyTuple declared, object?[] explicitMeta)
    {
        var type = PyType.Get("type");
        if (declared.Length > 1 || explicitMeta.Length is not (0 or 2)) throw FactoryUnsupported("multiple bases or keywords");
        PyClass? inherited = null;
        if (declared.Items is [PyClass parent])
        {
            var state = parent.RequirePublished();
            if (state.Meta) throw FactoryUnsupported("derived metaclass");
            inherited = state.Metaclass;
        }
        else if (declared.Items is [var root] && !ReferenceEquals(root, type) && !ReferenceEquals(root, PyBaseObject.Type))
            throw FactoryUnsupported("base identity");
        if (explicitMeta.Length == 0) return (object?)inherited ?? type;
        if (explicitMeta[0] is not PyClass selected || !ReferenceEquals(selected, explicitMeta[1]))
            throw FactoryUnsupported("metaclass declaration identity mismatch");
        if (!selected.RequirePublished().Meta
            || (inherited is not null && !ReferenceEquals(inherited, selected))
            || (declared.Items is [var value] && ReferenceEquals(value, type)))
            throw FactoryUnsupported("metaclass selection");
        return selected;
    }

    // 冷提交仅接收已经求值结束的 namespace，不接收类体回调；每次创建新身份。
    internal static PyClass BuildOwnedType(object actualMeta, string name, PyTuple declared, PyDict ns,
        object?[]? fresh = null)
    {
        var source = FactoryCaller();
        if (name.Contains('\0')) throw new PyValueError("type name must not contain null characters");
        if (declared.GetType() != typeof(PyTuple) || declared.Length > 1 || ns.GetType() != typeof(PyDict))
            throw FactoryUnsupported("base or namespace shape");
        var bases = declared.Length == 0 ? new PyTuple([PyBaseObject.Type]) : declared;
        PyClass? selected = actualMeta as PyClass;
        object type = PyType.Get("type");
        if (selected is null ? !ReferenceEquals(actualMeta, type) : !selected.RequirePublished().Meta)
            throw FactoryUnsupported("metaclass");
        bool meta = ReferenceEquals(bases.Items[0], type);
        PyClass? parent = bases.Items[0] as PyClass;
        if (meta && selected is not null) throw FactoryUnsupported("metametaclass");
        if (parent is not null)
        {
            var inherited = parent.RequirePublished();
            if (inherited.Meta) throw FactoryUnsupported("derived metaclass");
            if (inherited.Metaclass is not null && !ReferenceEquals(inherited.Metaclass, selected))
                throw FactoryUnsupported("metaclass selection");
        }
        else if (!meta && !ReferenceEquals(bases.Items[0], PyBaseObject.Type))
            throw FactoryUnsupported("base identity");

        // 直接 type 子类没有隐式实例描述符。产品类目前只接已能忠实发布的空槽布局。
        if (!ns.Contains("__module__") || (!meta && !ns.Contains("__slots__")))
            throw FactoryUnsupported("implicit descriptors or globals");
        var execution = PyTraceback.CallerSource(1).Origin as ModuleExecutionSource
            ?? selected?._publishedType?.Execution;
        if (fresh is not null && (meta || execution is null || fresh.Length != 1 || fresh[0] is not PyUnbound
            || selected is not null && selected.TryLookup("__init__", out _, out _)))
            throw FactoryUnsupported("class-cell creation hooks");
        var result = new PyClass(name) { BaseClass = parent };
        var fields = new PyDict();
        foreach (var (key, value) in ns.Entries())
        {
            if (key is not string member) throw FactoryUnsupported("non-string key");
            CheckField(source, member, value, meta, fresh, execution);
            result.Attributes[member] = value;
            if (member != "__qualname__") fields.Set(member, value);
        }
        if (!fields.Contains("__doc__"))
        {
            result.Attributes["__doc__"] = PyNone.Instance;
            fields.Set("__doc__", PyNone.Instance);
        }
        PyOps.FinalizeOrdinaryClass(result);
        if (!result.IsCompletedOrdinaryLexicalBase || (!meta && (!result.HasSlotLayout || result.HasInstanceDictionary)))
            throw FactoryUnsupported("storage layout");

        var order = new List<object?> { result };
        if (parent is not null) order.AddRange(parent.RequirePublished().Mro.Items);
        else
        {
            if (meta) order.Add(type);
            order.Add(PyBaseObject.Type);
        }
        var state = new PublishedType(source, meta, selected, bases, new PyTuple(order.ToArray()), fields);
        state.DefinitionCell = fresh;
        result._publishedType = state;
        try
        {
            if (selected is not null && selected.TryLookup("__init__", out var owner, out var init))
            {
                object? ret = PyObject.InvokeBound(init, owner, result, [name, declared, ns], [], []);
                if (ret is not null and not PyNone)
                    throw new PyTypeError($"__init__() should return None, not '{PyRepr.TypeName(ret)}'");
            }
            state.Ready = true;
            return result;
        }
        catch { state.Failed = true; throw; }
    }

    private void CheckPublishedWrite(string key, object? value)
    {
        RequirePublished(duringInit: true);
        if (key.StartsWith("__", StringComparison.Ordinal) || !DataField(value))
            throw FactoryUnsupported("post-definition protocol or descriptor mutation");
    }

    internal object PublishedProxy() =>
        PyMappingProxy.Create([RequirePublished(duringInit: true).Fields], [], []);

    private object? InvokePublished(object?[] args, string[] names, object?[] values)
    {
        var state = RequirePublished();
        if (state.Meta)
        {
            if (names.Length != 0 || args is not [string name, PyTuple bases, PyDict ns])
                throw FactoryUnsupported("metaclass argument shape");
            return BuildOwnedType(this, name, bases, ns);
        }
        if (state.Metaclass is { } meta && meta.TryLookup("__call__", out var owner, out var function))
            return PyObject.InvokeBound(function, owner, this, args, names, values);
        return InvokeTypeCall(PyType.Get("type"), this, args, names, values);
    }

    // 显式 type.__call__ 只跳过当前一次元类分派；没有线程开关，内层普通调用仍分派。
    internal static object? InvokeTypeCall(object root, object? target, object?[] args, string[] names, object?[] values)
    {
        if (!ReferenceEquals(root, PyType.Get("type")) || target is not PyClass cls
            || cls.RequirePublished().Meta || names.Length != values.Length)
            throw FactoryUnsupported("type.__call__ receiver");
        var slots = cls.GuardSpecialNew();
        if (slots.Special || slots.CustomNew) throw FactoryUnsupported("custom allocation");
        PyAbc.RequireConcrete(cls, args.Length + names.Length);
        try { return cls.ConstructOrdinary(slots, args, names, values); }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
    }
}
#endif

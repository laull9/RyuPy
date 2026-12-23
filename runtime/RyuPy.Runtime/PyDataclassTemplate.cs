// opt-in 空字段模板。凭证绑定一次模块执行的真实替换对象，绝不从可修改的 __name__
// 或 __dataclass_fields__ 推断。普通装饰器和动态 type 的其他布局仍走既有拒绝路径。
using System;

namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal PyDataclassTemplate? Template { get; set; }
}

internal sealed partial class PyDataclassTemplate(ModuleExecutionSource owner, string root, string? keyword = null, bool value = false)
{
    // 仅真实、已发布的构造函数可签发原地模板工厂；弱键不延长模块或函数存活期。
    private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<PyFunction, PyClass> Constructors = new();
    internal static bool TryGetConstructor(out PyClass? root)
    {
        root = null;
        return PyTraceback.CallerSource(1).Origin is PyFunction caller
            && Constructors.TryGetValue(caller, out root);
    }

    private ModuleExecutionSource Owner => owner;
    private string Root => root;
    private bool _finished;

    internal static PyClass Prepare(string name, object?[] bases, string plan)
    {
        if (PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource { Source.IsInstance: false } source)
            throw Unsupported("definition origin");
        PyDataclassTemplate template;
        if (plan.Length == 0 && bases.Length == 0)
            template = new(source, name);
        else
        {
            string[] parts = plan.Split(':');
            if (parts.Length is not (1 or 3) || parts.Length == 3
                    && (parts[1] is not ("0" or "1") || parts[2] is "" or "metaclass")
                || bases is not [PyClass { Template: { } witness } parent]
                || !ReferenceEquals(witness.Owner, source) || witness.Root != parts[0])
                throw Unsupported("base identity");
            witness.RequireRoot(parent);
            template = new(source, parts[0], parts.Length == 3 ? parts[2] : null, parts.Length == 3 && parts[1] == "1");
        }
        var result = (PyClass)PyOps.MakeClass(name, bases, null);
        result.Template = template;
        return result;
    }

    private void RequireRoot(PyClass parent)
    {
        _linked?.CheckParent(parent);
        if (!parent.DataclassSlotsReplacement || !parent.DataclassActive || parent.DataclassFrozen
            || parent.BaseClass is not null || !parent.HasSlotLayout || parent.HasInstanceDictionary
            || parent.DataclassFields is not { Length: 0 }
            || owner.NativeDataclassTemplates is not { } roots || !roots.TryGetValue(root, out var published)
            || !ReferenceEquals(parent, published)
            || !parent.Attributes.TryGetValue("__dataclass_fields__", out var fields) || fields is not PyDict { Count: 0 })
            throw Unsupported("unpublished or mutated root");
    }

    internal PyDataclassTemplate DynamicChild(PyClass parent, PyDict attributes, string[] keywords)
    {
        RequireRoot(parent);
        if (keywords.Length != 0 || attributes.Count != 1
            || !attributes.TryGet("__annotations__", out object? annotations)
            || annotations is not PyDict dict || dict.GetType() != typeof(PyDict))
            throw Unsupported("dynamic namespace");
        return new(owner, root);
    }

    // __set_name__ 守卫先执行。失败不重试同一对象、不发布全局绑定，保留用户回调已产生的副作用。
    internal void Finish(PyClass cls)
    {
        if (_finished || !cls.IsCompletedOrdinaryLexicalBase || cls.HasForeignHierarchy
            || cls.HasMultipleInheritance || cls.IsLexicalFactoryFamily)
            throw Unsupported("completion");
        _finished = true;
        if (cls.BaseClass is not { } parent) return;
        RequireRoot(parent);
        if (!parent.Attributes.TryGetValue("__init_subclass__", out var hook)
            || hook is not PyClassMethod { Value: PyFunction { UsesSuper: false } fn })
            throw Unsupported("subclass hook");
        PyObject.InvokeBound(fn, parent, cls, [], keyword is null ? [] : [keyword], keyword is null ? [] : [value]);
        _linked?.CheckParent(parent); // 用户回调可使注册或导出失效，不能据旧凭证发布。
    }

    internal void Validate(PyClass cls, bool frozen, PyDataclassSlots? options)
    {
        bool isRoot = cls.BaseClass is null;
        if (!_finished || frozen || options is not { Eq: false, KeywordOnly: true, MatchArgs: false } selected
            || selected.Init == isRoot || isRoot && !selected.ReplaceType
            || cls.DataclassSlotsReplacement || cls.HasMultipleInheritance || cls.HasForeignHierarchy
            || cls.IsLexicalFactoryFamily || cls.Attributes.ContainsKey("__slots__"))
            throw Unsupported("decoration");
        if (isRoot)
        {
            if (!cls.Attributes.TryGetValue("__new__", out var allocate)
                || allocate is not PyStaticMethod { Value: PyFunction { UsesSuper: false } }
                || !cls.Attributes.TryGetValue("__init_subclass__", out var hook)
                || hook is not PyClassMethod { Value: PyFunction { UsesSuper: false } }
                || cls.Attributes.ContainsKey("__annotations__") || cls.DataclassActive)
                throw Unsupported("root contract");
        }
        else RequireRoot(cls.BaseClass!);
        foreach (var (name, attribute) in cls.Attributes)
        {
            if (name is "__getattr__" or "__getattribute__" or "__class__" or "__classcell__"
                    or "__dict__" or "__weakref__" or "__bases__" or "__mro__"
                || !isRoot && name is "__new__" or "__init_subclass__"
                || !cls.DataclassActive && name is "__init__" or "__dataclass_fields__"
                || name is "__setattr__" or "__delattr__" && attribute is not PyFunction { UsesSuper: false }
                || attribute is IPyNativeDescriptor or PyInstance or PyProperty or PyDataclassField)
                throw Unsupported("protocol: " + name);
        }
        if (!cls.Attributes.TryGetValue("__annotations__", out object? raw)) return;
        if (raw is not PyDict annotations || annotations.GetType() != typeof(PyDict))
            throw Unsupported("annotations");
        foreach (var (key, annotation) in annotations.Entries())
        {
            if (key is not string field || field.Length == 0 || field.StartsWith("__", StringComparison.Ordinal)
                || !PyDataclassSlots.IsFieldName(field) || !SupportedAnnotation(annotation)
                || cls.BaseClass!.TryLookup(field, out _, out _))
                throw Unsupported("field");
        }
    }

    private static bool SupportedAnnotation(object? value) =>
        value is PyType or PyClass or PyNativeType or PyTypingAlias { IsNativeAlias: true } or PyTypingForm { Name: "Any" };

    internal PyDataclassTemplate Replacement() => new(owner, root) { _linked = _linked };

    internal void Publish(PyClass result)
    {
        if (result.BaseClass is not null) return;
        var roots = owner.NativeDataclassTemplates ??= new(StringComparer.Ordinal);
        if (roots.ContainsKey(root) || result.Attributes["__new__"] is not PyStaticMethod { Value: PyFunction fn }
            || !Constructors.TryAdd(fn, result))
            throw Unsupported("duplicate publication");
        roots.Add(root, result);
        _issuedModule = PyModules.TemplateModule(owner, 1);
        _issuedHook = result.Attributes["__init_subclass__"];
        _issuedNew = result.Attributes["__new__"];
    }

    internal static bool InvokeMutation(PyInstance receiver, string method, string name, object? value)
    {
        if (!receiver.Class.TryLookup(method, out var declaring, out var hook)) return false;
        if (hook is not PyFunction { UsesSuper: false } fn) throw Unsupported("mutation hook");
        PyObject.InvokeBound(fn, declaring, receiver, method == "__setattr__" ? [name, value] : [name], [], []);
        return true;
    }

    private static PyNotImplementedError Unsupported(string reason) =>
        new("unsupported native dataclass template " + reason);
}

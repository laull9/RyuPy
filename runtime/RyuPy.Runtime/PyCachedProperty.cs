// functools.cached_property：普通类在冷终结点命名，实例的真实字典是唯一缓存。
// 不注册通用 Python 描述符，也不把每实例结果保存在描述符或静态表内。
namespace RyuPy.Runtime;

internal sealed class PyCachedProperty : PyNativeObject, IPyNativeDescriptor
{
    private static readonly PyFunction Constructor = PyNativeFunctions.Create("cached_property",
        ["func"], [null], 1, args => new PyCachedProperty(args[0]));
    internal static readonly PyNativeType Type = new("cached_property", "functools",
        (args, names, values) => Constructor.Body(Constructor, args, names, values), x => x is PyCachedProperty);

    private readonly object? _function;
    private object? _doc;
    private string? _name;

    private PyCachedProperty(object? function)
    {
        _function = function;
        try { _doc = PyObject.GetAttr(function, "__doc__"); }
        catch (PyAttributeError) { _doc = PyNone.Instance; }
    }

    public override string TypeName => "cached_property";
    public override object? GetAttr(string name) => name switch
    {
        "func" => _function,
        "__doc__" => _doc,
        "attrname" => (object?)_name ?? PyNone.Instance,
        "__set_name__" => PyNativeFunctions.Create(name, ["owner", "name"], [null, null], 2,
            args => { SetName(args[1] as string ?? throw new PyTypeError("attribute name must be string")); return null; }),
        "__get__" => PyNativeFunctions.Create(name, ["instance", "owner"], [null, PyNone.Instance], 1,
            args => Read(args[0])),
        _ => throw Missing(name),
    };

    // 文档是包装对象自身元数据，复制不应改写函数或让两个描述符共享缓存。
    public override void SetAttr(string name, object? value)
    {
        if (name != "__doc__") throw Missing(name);
        _doc = value;
    }

    // 冷类布局凭据只消费已经命名的真实规范描述符与普通方法实物。
    internal bool IsNamedOrdinaryMethod(string name) => _name == name && _function is PyFunction;

    internal void SetName(string name)
    {
        if (_name is not null && _name != name)
            throw new PyTypeError($"Cannot assign the same cached_property to two different names ('{_name}' and '{name}').");
        _name = name;
    }

    public object? Bind(PyClass owner, object? self) => Read(self);

    private object? Read(object? self)
    {
        if (self is null or PyNone) return this;
        string name = _name ?? throw new PyTypeError("Cannot use cached_property instance without calling __set_name__ on it.");
        if (self is not PyInstance instance || !instance.Class.HasInstanceDictionary)
            throw new PyTypeError($"No '__dict__' attribute on '{PyRepr.TypeName(self)}' instance to cache '{name}' property.");
        if (!instance.Class.HasSlotLayout || !instance.Class.HasOrdinaryLexicalLayout)
            throw new PyNotImplementedError("cached_property requires an ordinary class with a materialized instance dictionary");
        // 保存的规范描述符直接调用 __get__ 也必须检查本次真实链接接收者。
        instance.Class.RequireLinkedCachedDictionaryReady();
        // 直接调用 __get__ 和 super 查找也可能命中。用户代码可替换字典，仍写入调用前捕获的原字典。
        PyDict cache = instance.SlotDictionary;
        if (cache.TryGet(name, out object? result)) return result;
        result = PyOps.CallValue(_function, [instance], [], []);
        cache.Set(name, result);
        return result;
    }
}

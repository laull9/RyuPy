// Values 保存真实可变属性字典；初始化浅拷贝，显式传入解析时可保留对象身份。
using System;
namespace RyuPy.Runtime;

/// <summary>optparse 结果对象，与 argparse.Namespace 是不同的实际类型。</summary>
public sealed class PyOptparseValues : PyNativeObject
{
    internal PyDict Attributes = new();
    private static readonly PyFunction Factory = PyNativeFunctions.Create("Values", ["defaults"], [null], 0, a => new PyOptparseValues(a[0]));
    internal static object? Construct(object?[] args, string[] names, object?[] values) => PyOptparse.Call(Factory, args, names, values);
    internal PyOptparseValues(object? defaults)
    {
        if (!PyOps.Truthy(defaults)) return;
        if (defaults is not PyDict dict) throw PyOptparse.Unsupported("custom Values defaults mapping");
        foreach (var (key, value) in dict.Entries()) SetAttr(PyOptparse.Text(key), value);
    }
    /// <inheritdoc/>
    public override string TypeName => "Values";
    /// <inheritdoc/>
    public override object? GetAttr(string name)
    {
        if (name == "__dict__") return Attributes;
        if (name == "__class__") return PyOptparse.ValuesType;
        if (Attributes.TryGet(name, out object? value))
        {
            if (name.StartsWith("__", StringComparison.Ordinal)) throw PyOptparse.Unsupported("Values instance special slots via __dict__");
            return value ?? PyNone.Instance;
        }
        return name switch
        {
            "__class__" => PyOptparse.ValuesType,
            "ensure_value" => PyNativeFunctions.Create(name, ["attr", "value"], [null, null], 2,
                a => EnsureValue(a[0], a[1])),
            "__hash__" => PyNone.Instance,
            "__eq__" => PyNativeFunctions.Create(name, ["other"], [null], 1, a =>
                a[0] is PyOptparseValues other ? PyOps.Compare(PyOps.Eq, Attributes, other.Attributes)
                : a[0] is PyDict dict ? PyOps.Compare(PyOps.Eq, Attributes, dict) : PyNotImplemented.Instance),
            _ => throw Missing(name),
        };
    }
    // 缺失和 None 才设默认值；已有空列表、假值和自定义对象均保留身份。
    private object? EnsureValue(object? attr, object? fallback)
    {
        // 属性名须为真实字符串；不能调用用户 __str__ 把无效名称转成键。
        if (!PyStringLayout.TryGet(attr, out string name))
            throw PyOptparse.Own(new PyTypeError($"attribute name must be string, not '{PyRepr.TypeName(attr)}'"));
        if (name.StartsWith("__", StringComparison.Ordinal)) throw PyOptparse.Unsupported("special Values destination");
        bool found;
        try { _ = GetAttr(name); found = true; }
        catch (PyAttributeError)
        {
            // 未实现的方法仍是 CPython 的已有属性，不能误当缺失并写入。
            if (name is "read_file" or "read_module" or "_update" or "_update_loose" or "_update_careful")
                throw PyOptparse.Unsupported("unimplemented Values method destination");
            found = false;
        }
        if (!found || PyOptparse.None(GetAttr(name))) SetAttr(name, fallback);
        return GetAttr(name);
    }
    /// <inheritdoc/>
    public override void SetAttr(string name, object? value)
    {
        if (name == "__dict__")
        {
            if (value is PyOrderedDict) throw PyOrderedDict.Unsupported("optparse Values metadata storage");
            Attributes = value as PyDict ?? throw PyOptparse.Own(new PyTypeError("__dict__ must be set to a dictionary")); return;
        }
        // 原生隐式槽尚无独立实例槽隔离，不能接受后错误改变内建身份/比较。
        if (name.StartsWith("__", StringComparison.Ordinal)) throw PyOptparse.Unsupported("Values special attribute mutation");
        Attributes.Set(name, value);
    }
    /// <inheritdoc/>
    public override void DelAttr(string name)
    {
        if (name.StartsWith("__", StringComparison.Ordinal)) throw PyOptparse.Unsupported("Values special attribute deletion");
        if (!Attributes.TryGet(name, out _)) throw Missing(name);
        Attributes.Delete(name);
    }
    /// <inheritdoc/>
    public override string PythonStr() => PyRepr.Str(Attributes);
    /// <inheritdoc/>
    public override string PythonRepr() => PyOptparse.ReprIdentity(this, "Values", PythonStr());
}

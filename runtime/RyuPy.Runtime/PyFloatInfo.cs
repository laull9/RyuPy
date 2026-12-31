using System;
using System.Text;

namespace RyuPy.Runtime;

/// <summary>本机 binary64 的只读 sys.float_info；使用现有原生类型及 tuple 协议。</summary>
/// <remarks>不开放通用 struct-sequence 构造或类级字段描述符；不改变 tuple/类型系统。</remarks>
public sealed class PyFloatInfo : PyNativeObject
{
    private static readonly string[] Names =
    [
        "max", "max_exp", "max_10_exp", "min", "min_exp", "min_10_exp",
        "dig", "mant_dig", "epsilon", "radix", "rounds",
    ];

    private static readonly PyNativeType OwnType = CreateType();

    /// <summary>进程的原生浮点信息对象。</summary>
    public static PyFloatInfo Instance { get; } = new();

    private readonly PyTuple _items = new([
        double.MaxValue, 1024L, 308L,
        // 最小正正规数（不是 .NET double.Epsilon，即最小正次正规数）。
        BitConverter.Int64BitsToDouble(0x0010000000000000L), -1021L, -307L,
        15L, 53L, BitConverter.Int64BitsToDouble(0x3CB0000000000000L), 2L, 1L,
    ]);

    private PyFloatInfo() { }

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("float_info", "sys", null, value => value is PyFloatInfo, "tuple");
        var tuple = PyType.Get("tuple");
        // 与已登记的 tuple 祖先一致；仅记录真实现有内建类型身份，不启用其它继承机制。
        type.SetAttr("__base__", tuple);
        type.SetAttr("__bases__", new PyTuple([tuple]));
        type.SetAttr("__mro__", new PyTuple([type, tuple, PyBaseObject.Type]));
        type.SetAttr("n_fields", (long)Names.Length);
        type.SetAttr("n_sequence_fields", (long)Names.Length);
        type.SetAttr("n_unnamed_fields", 0L);
        return type;
    }

    /// <inheritdoc />
    public override string TypeName => "float_info";

    /// <inheritdoc />
    public override object? GetAttr(string name)
    {
        int field = Array.IndexOf(Names, name);
        if (field >= 0) return _items.Items[field];
        return name switch
        {
            "n_fields" or "n_sequence_fields" => (long)Names.Length,
            "n_unnamed_fields" => 0L,
            "__class__" => OwnType,
            "__iter__" => Method(name, [], [], 0, _ => PyIter.Create(_items)),
            "__len__" => Method(name, [], [], 0, _ => (long)_items.Length),
            "__getitem__" => Method(name, ["index"], [null], 1, a => PyOps.GetItem(_items, a[0])),
            "__contains__" => Method(name, ["value"], [null], 1, a => PyOps.Contains(_items, a[0])),
            "__hash__" => Method(name, [], [], 0, _ => PyHash.Of(_items)),
            "count" => Method(name, ["value"], [null], 1, a => Count(a[0])),
            "index" => Method(name, ["value"], [null], 1, a => Index(a[0])),
            "__eq__" => Compare(name, PyOps.Eq), "__ne__" => Compare(name, PyOps.Ne),
            "__lt__" => Compare(name, PyOps.Lt), "__le__" => Compare(name, PyOps.Le),
            "__gt__" => Compare(name, PyOps.Gt), "__ge__" => Compare(name, PyOps.Ge),
            _ => throw MissingField(name),
        };
    }

    // 单参数 count/index 与普通 tuple 使用相同元素相等规则；不扩大普通 tuple 方法签名。
    private long Count(object? value)
    {
        long count = 0;
        foreach (object? item in _items.Items)
            if (ReferenceEquals(item, value) || PyHash.Equal(item, value)) count++;
        return count;
    }

    private long Index(object? value)
    {
        for (int i = 0; i < _items.Length; i++)
            if (ReferenceEquals(_items.Items[i], value) || PyHash.Equal(_items.Items[i], value)) return i;
        throw new PyValueError("tuple.index(x): x not in tuple");
    }

    private PyFunction Compare(string name, int op) => Method(name, ["other"], [null], 1, a =>
    {
        object? other = a[0] is PyFloatInfo info ? info._items : a[0];
        return other is PyTuple tuple ? PyOps.Compare(op, _items, tuple) : PyNotImplemented.Instance;
    });

    private static PyFunction Method(string name, string[] names, object?[] defaults, int required,
        Func<object?[], object?> body) =>
        PyNativeFunctions.Create(name, names, defaults, required, body, Array.ConvertAll(names, _ => "posonly"));

    private static PyAttributeError MissingField(string name) =>
        new($"'sys.float_info' object has no attribute '{name}'");

    private static PyAttributeError MutationError(string name) =>
        Array.IndexOf(Names, name) >= 0 ? new PyAttributeError("readonly attribute") : MissingField(name);

    /// <inheritdoc />
    public override void SetAttr(string name, object? value) => throw MutationError(name);
    /// <inheritdoc />
    public override void DelAttr(string name) => throw MutationError(name);

    /// <inheritdoc />
    public override string PythonRepr()
    {
        var result = new StringBuilder("sys.float_info(");
        for (int i = 0; i < Names.Length; i++)
        {
            if (i != 0) result.Append(", ");
            result.Append(Names[i]).Append('=').Append(PyRepr.Repr(_items.Items[i]));
        }
        return result.Append(')').ToString();
    }
}

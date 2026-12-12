// type 调用的 ** 映射在下一组实参求值之前冻结。没有使用 type 的其它对象保留原始值。
// seen 仅属于这一次调用，跨 yield 后继续使用；没有全局注册或按函数名猜测。
using System;

namespace RyuPy.Runtime;

public static partial class PyOps
{
    private static readonly PyType CanonicalType = PyType.Get("type");

    /// <summary>只为真实 type 分配状态；非目标没有字典、包装或映射遍历。</summary>
    public static object BeginTypeKeywords(bool capturedTarget, object? target) =>
        capturedTarget && ReferenceEquals(target, CanonicalType) ? new PyDict() : PyNone.Instance;

    /// <summary>普通关键字登记名字，** 映射返回本次快照。空名字仅为编译器的分组标志。</summary>
    public static object? CaptureTypeKeyword(object seen, string name, object? value)
    {
        if (ReferenceEquals(seen, PyNone.Instance)) return value;
        if (seen is not PyDict keys) throw new PyTypeError("expected private keyword state");
        if (name.Length != 0)
        {
            Remember(keys, name);
            return value;
        }
        var captured = new PyDict();
        if (value is PyOrderedDict or PyMappingProxy || value is PyDictInstance derived && PyDictSubclassDispatch.HasCustomIterator(derived))
        {
            var group = PyMappingProxyConsumers.Keywords([null], [value]);
            for (int i = 0; i < group.Names.Length; ++i)
            {
                Remember(keys, group.Names[i]);
                captured.Set(group.Names[i], group.Values[i]);
            }
            return captured;
        }
        PyDict? mapping = value switch
        {
            PyDict dictionary => dictionary,
            PyDictInstance instance => instance.Payload,
            IPyNativeMapping native => native.Dictionary,
            _ => null,
        };
        if (mapping is null)
        {
            if (value is PyInstance or IPyForeignObject)
                throw new PyNotImplementedError("type() custom keyword mapping is not supported");
            throw new PyTypeError($"type() argument after ** must be a mapping, not {PyRepr.TypeName(value)}");
        }
        foreach (var (key, item) in mapping.Entries())
        {
            if (key is string text) Remember(keys, text);
            else if (key is not (null or PyNone or int or long or double or bool))
                throw new PyNotImplementedError("type() custom keyword key is not supported");
            captured.Set(key, item);
        }
        return captured;
    }

    private static void Remember(PyDict keys, string name)
    {
        if (keys.Contains(name))
            throw new PyTypeError($"type() got multiple values for keyword argument '{name}'");
        keys.Set(name, true);
    }
}

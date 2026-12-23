#if NATIVE_INSPECT_KINDS
// 查询实际编译函数的种类，不解包 __wrapped__、不调用用户函数，也不读取可伪造的 __code__。
// 仅承诺 3.9.25、3.12.13、3.13.3 的已比对交集。可调用鸭子类型与 marker 尚未建模。
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal static class PyInspectPredicates
{
    // 组合根的 provider 安装/撤销不随 Lazy 首次引用固定；用户已写的普通属性先查。
    private static readonly Dictionary<string, object?> Methods = Create();
    internal static bool TryGet(string name, out object? value)
    {
        value = null;
        return PyProvider.Current is null && PyInspectForeign.Current is null
            && Methods.TryGetValue(name, out value);
    }

    private static Dictionary<string, object?> Create()
    {
        var exports = new Dictionary<string, object?>(System.StringComparer.Ordinal);
        Add("isgeneratorfunction", 1);
        Add("iscoroutinefunction", 2);
        Add("isasyncgenfunction", 3);
        Add("isroutine", 4);
        return exports;

        void Add(string name, int predicate) =>
            exports.Add(name, PyInspectModule.Method(name, (a, n, v) =>
            {
                var bound = PyInspectModule.Arguments(name, [predicate == 4 ? "object" : "obj"],
                    ["pos"], [null], 1, a, n, v);
                return Query(bound[0], predicate);
            }));
    }

    private static bool Query(object? value, int predicate)
    {
        if (PyProvider.Current is not null || PyInspectForeign.Current is not null)
            throw new PyNotImplementedError("native inspect kinds do not support foreign bridges");
        // partial 本身不是 routine。绑定方法先于 partial 解包；反顺序在 3.9 和 3.12 上不同。
        bool partial = value is PyPartial;
        if (value is PyBoundMethod method) value = method.Target;
        if (value is PyPartial && !partial)
            throw new PyNotImplementedError("unsupported method of partial");
        while (value is PyPartial layer)
        {
            if (PyInspectModule.OptionalAttr(layer, "__partialmethod__", out _))
                throw new PyNotImplementedError("partialmethod requires a versioned contract");
            value = layer.GetAttr("func");
        }
        if (value is not PyFunction function)
            throw new PyNotImplementedError("native inspect requires an exact compiled callable");
        long kind = PyInspectFunctionKind.NativeKind(function);
        if (predicate == 4) return !partial;
        if (PyInspectModule.OptionalAttr(function, "__partialmethod__", out _))
            throw new PyNotImplementedError("partialmethod requires a versioned contract");
        if (predicate == 2 && kind != 2 && PyInspectModule.OptionalAttr(function, "_is_coroutine_marker", out _))
            throw new PyNotImplementedError("coroutine markers require a versioned contract");
        return kind == predicate;
    }
}
#endif

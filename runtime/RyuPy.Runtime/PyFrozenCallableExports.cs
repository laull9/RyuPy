// 普通编译公开函数字段的冷写收据：只绑定这次实际注册，不授予执行或其它模块权限。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class PyFrozenCallableExports
{
    private readonly PyModuleInit init;
    private readonly PyModuleGet get;
    private readonly PyModuleSet set;
    private readonly HashSet<string> keys;
    [ThreadStatic] private static HashSet<PyModule>? active;

    internal PyFrozenCallableExports(string encoded, PyModuleInit init, PyModuleGet get, PyModuleSet set)
    {
        if (string.IsNullOrEmpty(encoded) || init is null || get is null || set is null)
            throw new PyNotImplementedError("invalid frozen callable export receipt");
        this.init = init;
        this.get = get;
        this.set = set;
        keys = new HashSet<string>(StringComparer.Ordinal);
        foreach (string key in encoded.Split('\0'))
        {
            if (key.Length == 0 || key.StartsWith("__", StringComparison.Ordinal) || !keys.Add(key))
                throw new PyNotImplementedError("invalid frozen callable export receipt");
        }
    }

    internal bool Owns(PyModuleInit i, PyModuleGet g, PyModuleSet s) =>
        ReferenceEquals(init, i) && ReferenceEquals(get, g) && ReferenceEquals(set, s);

    internal bool Contains(string key) => keys.Contains(key);

    // 恶意/错误宿主可以构造自己的注册，不能藉此绕开已有生成setter或无限递归。
    // 真正匹配的编译setter仅比较真实字段后返回/抛错，不会再次进入SetDynamic。
    internal static void Redirect(PyModule module, string key, object? value)
    {
        var stack = active ??= new HashSet<PyModule>(ReferenceEqualityComparer.Instance);
        if (!stack.Add(module))
            throw new PyNotImplementedError("recursive frozen callable export setter");
        try { module.SetAttr(key, value); }
        finally { stack.Remove(module); }
    }
}

// 仅在内核符号实验构建中：事务化发布两个原生模块属性，撤回时不修改用户重绑定的值。
#if RYUPY_NATIVE_TEXT_ABI
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;
public static partial class PyModules
{
    /// <summary>调用点在系统初始化之后、用户模块注册之前；只使用原有原生模块字典。</summary>
    public static IDisposable PublishTextInterfaces(object root, object lookup)
    {
        var io = Import("io");
        var codecs = Import("codecs");
        if (PyProvider.Current is not null || PyForeignClassBridge.Current is null ||
            !io.IsNativeRegistration || !codecs.IsNativeRegistration ||
            Registry["io"].NativeStore is not { } a || Registry["codecs"].NativeStore is not { } b ||
            !a.TryGetValue("TextIOWrapper", out var previous) || !ReferenceEquals(previous, PyTextStreamIdentity.Type) ||
            b.ContainsKey("lookup") || io.DynamicAttributes.ContainsKey("TextIOWrapper") || codecs.DynamicAttributes.ContainsKey("lookup"))
            throw new InvalidOperationException("原生接口注册身份冲突");
        var lease = new TextInterfaceRegistration(a, b, root, lookup);
        try
        {
            io.SetAttr("TextIOWrapper", root);
            codecs.SetAttr("lookup", lookup);
            return lease;
        }
        catch { lease.Dispose(); throw; }
    }

    private sealed class TextInterfaceRegistration(Dictionary<string, object?> io,
        Dictionary<string, object?> codecs, object root, object lookup) : IDisposable
    {
        public void Dispose()
        {
            if (io.TryGetValue("TextIOWrapper", out object? a) && ReferenceEquals(a, root))
                io["TextIOWrapper"] = PyTextStreamIdentity.Type;
            if (codecs.TryGetValue("lookup", out object? b) && ReferenceEquals(b, lookup))
                codecs.Remove("lookup");
        }
    }
}
#endif

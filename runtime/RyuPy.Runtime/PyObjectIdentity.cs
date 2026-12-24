// 类型驻留对象与原生对象有限身份映射；其它属性协议留在PyObject。
using System;
using System.Collections.Concurrent;

namespace RyuPy.Runtime;

/// <summary>
/// Python 类型对象的最小表示（<c>type(x)</c> 的结果）。
/// </summary>
/// <remarks>
/// 内建类型对象按名字驻留：<c>type(True) is bool</c>、<c>int is int</c> 这类身份比较
/// 依赖它。用户类不用 <see cref="PyType"/>，而是直接使用 <see cref="PyClass"/> 对象，
/// 这样 <c>type(instance) is SomeClass</c> 仍是引用比较。
/// </remarks>
public sealed class PyType
{
    private static readonly ConcurrentDictionary<string, PyType> Cache = new(StringComparer.Ordinal);

    /// <summary>类型名，例如 <c>ValueError</c>。</summary>
    public string Name { get; }

    private PyType(string name) => Name = name;

    /// <summary>取驻留的类型对象。</summary>
    public static PyType Get(string name) => Cache.GetOrAdd(name, static n => new PyType(n));

    /// <summary>与 CPython 一致的 <c>repr</c> 形式。</summary>
    public override string ToString() => $"<class '{(Name == "JSONDecodeError" ? "json.decoder." : Name == "error" ? "re." : Name == "BadGzipFile" ? "gzip." : Name == "BadZipFile" ? "zipfile." : Name == "GetoptError" ? "getopt." : Name == "ParseError" ? "xml.etree.ElementTree." : PyOptParseExceptions.IsType(Name) ? "optparse." : PyTyping.IsMetadataType(Name) ? "typing." : "")}{Name}'>";
}

public static partial class PyObject
{
    // 短名只选分支，不认证宿主或代理的名义身份；其它原生对象沿用原注册表。
    private static object NativeInstanceType(PyNativeObject native)
    {
        if (native is PyPrimitiveNumberMembers.Descriptor descriptor) return descriptor.TypeIdentity;
        if (native is PyPrimitiveNumberMembers.Protocol) return PyType.Get("method-wrapper");
        // 日志类型按真实 sealed 载体确定，不由短名回查或用户同名实例授权。
        if (native is PyLoggingNullHandler) return PyLoggingTypes.NullHandler;
        if (native is PyLoggingHandler handler)
            return handler.DynamicError ? PyLoggingTypes.StderrHandler : PyLoggingTypes.StreamHandler;
        if (native is PyLogger logger) return logger.IsRoot ? PyLoggingTypes.RootLogger : PyLoggingTypes.Logger;
        string name = native.TypeName;
        if (name == "TextIOWrapper")
            return PyTextStreamIdentity.Accepts(native) ? PyTextStreamIdentity.Type : PyType.Get(name);
        return (object?)PyNativeType.LookupByName(name) ?? PyType.Get(native.TypeName);
    }
}

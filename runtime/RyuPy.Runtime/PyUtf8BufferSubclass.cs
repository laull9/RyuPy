// 仅直接单基类与继承的原生初始化。真正的 PyUtf8Buffer 既是方法接收者，也是 Python 实例。
// 不创设 PyInstance 或另建流仿冒 C 布局；未知特殊槽、析构和原生方法遮蔽在发布前拒绝。
#if NATIVE_UTF8_BUFFER_SUBCLASS
using System;
using System.Collections.Generic;
namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool HasUtf8Layout;
    private bool utf8Ready;
    private PyTuple? utf8Bases;
    internal PyTuple Utf8Bases => utf8Bases ??= new PyTuple([PyTextStreamIdentity.Type]);
    internal void FinalizeUtf8Layout()
    {
        if (BaseClass is not null || HasMultipleInheritance || HasForeignHierarchy || BuiltinBase is not null
            || ExceptionFactory is not null || HasStringLayout || HasListLayout || HasDictLayout || HasEnumMetadata
            || DataclassActive || !IsNativeRuntimeClass || !PyUtf8Buffer.NativeDomain)
            throw new PyNotImplementedError("unsupported native UTF-8 class layout");
        foreach (var pair in Attributes) CheckUtf8Member(pair.Key, pair.Value);
        utf8Ready = true;
    }
    internal void RequireUtf8Ready()
    {
        if (!utf8Ready || !PyUtf8Buffer.NativeDomain || DataclassActive || HasEnumMetadata)
            throw new PyNotImplementedError("unpublished or decorated UTF-8 subclass");
    }
    internal void GuardUtf8Member(string name, object? replacement)
    {
        // 定义期先完成整个类体，末尾再核整张表；发布后则必须先核再改绑。
        if (utf8Ready) CheckUtf8Member(name, replacement);
    }
    private static void CheckUtf8Member(string name, object? value)
    {
        if (name is "__doc__" or "__qualname__" or "__module__" or "__annotations__") return;
#if NATIVE_UTF8_BUFFER_INIT
        if (name == "__init__" && value is (null or PyFunction)) return;
#endif
        bool protocol = name.StartsWith("__", StringComparison.Ordinal) && name.EndsWith("__", StringComparison.Ordinal);
        if (protocol || PyUtf8Buffer.Reserved(name) ||
            value is not (null or PyNone or bool or long or int or string or double or PyFunction))
            throw new PyNotImplementedError("unsupported native UTF-8 subclass member: " + name);
    }
}

internal sealed partial class PyUtf8Buffer
{
    internal static bool NativeDomain => PyProvider.Current is null && PyForeignClassBridge.Current is null;
    internal static bool TryClassAttribute(PyClass cls, string name, out object? value)
    {
#if NATIVE_UTF8_BUFFER_INIT
        if (name == "__new__") { value = PyBaseObjectMethods.Unbound(name); return true; }
        if (name == "__init__") { value = cls.Attributes.TryGetValue(name, out var init) ? init : TextInitializer.Unbound; return true; }
#endif
        if (name == "__base__") { value = PyTextStreamIdentity.Type; return true; }
        if (name is "__dict__" or "__mro__" or "mro" or "__new__" or "__init__" or "__del__"
            or "__reduce__" or "__reduce_ex__" or "__getstate__" || Reserved(name))
            throw new PyNotImplementedError("native UTF-8 subclass class descriptor: " + name);
        value = null; return false;
    }
    internal static readonly PyNativeType IoBase = new("IOBase", "io", null, x => x is PyIOStream or PyStandardStream or PyUtf8Buffer);
    internal static readonly PyNativeType TextBase = new("TextIOBase", "io", null, x => x is PyIOTextMemory || PyTextStreamIdentity.Accepts(x), "IOBase");
    internal static bool IsRealBase(PyNativeType type) => ReferenceEquals(type, PyTextStreamIdentity.Type)
        || ReferenceEquals(type, IoBase) || ReferenceEquals(type, TextBase);
    internal PyClass? Subtype { get; private set; }
    private Dictionary<string, object?>? fields;

    internal static object CreateSubtype(PyClass cls, object?[] args, string[] names, object?[] values)
    {
        cls.RequireUtf8Ready();
        // 完整验证实参并取得真实存储后才发布子类身份；错误不转移 buffer 所有权。
#if NATIVE_UTF8_BUFFER_INIT
        var stream = Allocate(cls);
        if (cls.Attributes.TryGetValue("__init__", out var handler))
        {
            object? returned = PyObject.InvokeBound(handler, cls, stream, args, names, values);
            if (returned is not (null or PyNone))
                throw new PyTypeError($"__init__() should return None, not '{PyRepr.TypeName(returned)}'");
        }
        else stream.Initialize(args, names, values);
        return stream;
#else
        var stream = (PyUtf8Buffer)Create(args, names, values)!;
        stream.Subtype = cls;
        return stream;
#endif
    }
    // 含尚未开放的根方法，防止任意字段隐藏实际 C 槽或改变 close/detach 的虚调度。
    internal static bool Reserved(string name) => name is "encoding" or "errors" or "buffer" or "closed" or "newlines"
        or "line_buffering" or "write_through" or "read" or "write" or "flush" or "close" or "detach" or "seek"
        or "tell" or "seekable" or "readable" or "writable" or "isatty" or "reconfigure" or "truncate" or "readline"
        or "readlines" or "writelines" or "fileno" or "name" or "mode" or "_CHUNK_SIZE" or "_checkClosed"
        or "_checkReadable" or "_checkSeekable" or "_checkWritable" or "_finalizing";
    private bool TrySubtypeAttr(string name, out object? value)
    {
        if (name == "__class__") { value = Subtype; return true; }
        if (name == "__dict__") throw new PyNotImplementedError("native UTF-8 subclass instance dictionary reflection");
        if (fields is not null && fields.TryGetValue(name, out value)) return true;
        if (Subtype!.Attributes.TryGetValue(name, out object? member))
        { value = PyObject.Bind(member, Subtype, this); return true; }
        value = null; return false;
    }
    private static void GuardUserField(string name)
    {
        if (Reserved(name) || name.StartsWith("__", StringComparison.Ordinal) && name.EndsWith("__", StringComparison.Ordinal))
            throw new PyNotImplementedError("native UTF-8 subclass field shadows native protocol: " + name);
    }
    public override void SetAttr(string name, object? value)
    {
        if (Subtype is null) { base.SetAttr(name, value); return; }
        GuardUserField(name); (fields ??= new(StringComparer.Ordinal))[name] = value;
    }
    public override void DelAttr(string name)
    {
        if (Subtype is null) { base.DelAttr(name); return; }
        GuardUserField(name);
        if (fields is null || !fields.Remove(name)) throw Missing(name);
    }
}
#endif

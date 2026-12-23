// 只有临时 B 树的模块注册调用此入口。仅 UTF-8 正缓存，不是通用搜索注册表。
using System.Collections.Generic;
namespace RyuPy.Runtime;

internal sealed class PrivateLookup : PyNativeObject, IPyNativeCallable
{
    private readonly Utf8Registry registry = new();

    internal static Dictionary<string, object?> Bind(Dictionary<string, object?> members)
    {
        members.Add("CodecInfo", Utf8Info.Type);
        members.Add("lookup", new PrivateLookup());
        return members;
    }

    public override string TypeName => "builtin_function_or_method";
    public override object? GetAttr(string name) => name switch
    {
        "__name__" => "lookup",
        "__module__" => "_codecs",
        _ => throw Missing(name),
    };

    public object Invoke(object?[] args, string[] names, object?[] values)
    {
        if (names.Length != 0) throw new PyTypeError("_codecs.lookup() takes no keyword arguments");
        if (args.Length != 1) throw new PyTypeError($"_codecs.lookup() takes exactly one argument ({args.Length} given)");
        return registry.Find(args[0]) ?? throw new PyNotImplementedError("private UTF-8 lookup: unresolved codec");
    }
}

// typing.IO 为有限的真正 Generic 子类订阅入口。仅认 IO 根，保留未转换参数的独立缓存。
namespace RyuPy.Runtime;

public static partial class PyTyping
{
    private static readonly PyTypingRawCache<PyClass> IoCache = new(IoUncached);

    internal static object SubscribeIo(PyClass cls, object? parameter) => IoCache.Subscribe(cls, parameter);

    private static object IoUncached(PyClass cls, object? parameter)
    {
        object?[] args = parameter is PyTuple tuple ? tuple.Items : [parameter];
        var normalized = new object[args.Length];
        for (int i = 0; i < args.Length; i++) normalized[i] = ConvertAliasArgument(args[i]);
        PyTypingGeneric.GuardExport(Attributes.Value);
        GuardHelper("Protocol");
        if (PyTypingIo.AnyStr.HasPrepareSubstitution)
            throw PyTypingIo.Unsupported("typing.IO parameter preparation hook is not supported");
        GuardHelper("_check_generic");
        if (args.Length != 1)
            throw PyTypingIo.Error(new PyTypeError($"Too {(args.Length > 1 ? "many" : "few")} arguments for {PyTypingIo.ClassRepr(cls)};"
                + $" actual {args.Length}, expected 1"));
        GuardHelper("TypeVarTuple");
        GuardHelper("_GenericAlias");
        GuardHelper("_TypingEllipsis");
        GuardHelper("_collect_parameters");
        RequireOrdinaryParameters(normalized[0]);
        return new PyTypingAlias("IO", cls, normalized);
    }
}

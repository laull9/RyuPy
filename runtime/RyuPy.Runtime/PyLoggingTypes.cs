// logging 公开的原生类型驻留；真实物理父边与载体接受条件由此统一签发。
namespace RyuPy.Runtime;

internal static class PyLoggingTypes
{
    private static bool AcceptsHandler(object? value) => value is PyLoggingHandler or PyLoggingNullHandler;
    // 这些类型不进入全局短名注册表；PyObject.TypeOf 从实际 sealed carrier 取驻留身份。
    // 无关宿主对象的 TypeName 即便相同，也不能通过通用短名回查冒充日志类型。
    // Filterer 与 Handler 的独立构造、记录过滤与用户子类协议未验证。
    internal static readonly PyNativeType Filterer = PyNativeType.DefineUnregistered("Filterer", "logging",
        (_, _, _) => throw new PyNotImplementedError("construction of logging.Filterer is not supported"),
        value => value is PyLogger || AcceptsHandler(value));
    internal static readonly PyNativeType Handler = PyNativeType.DefineUnregistered("Handler", "logging",
        (_, _, _) => throw new PyNotImplementedError("construction of logging.Handler is not supported"), AcceptsHandler);
    internal static readonly PyNativeType Logger = PyNativeType.DefineUnregistered("Logger", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("Logger", ["name", "level"], [null, 0L], 1,
            a => new PyLogger(PyCast.ToStr(a[0]), PyLogging.Level(a[1]))), args, names, values), value => value is PyLogger);
    internal static readonly PyNativeType RootLogger = PyNativeType.DefineUnregistered("RootLogger", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("RootLogger", ["level"], [null], 1,
            a => new PyLogger("root", PyLogging.Level(a[0]), true)), args, names, values), value => value is PyLogger { IsRoot: true });
    internal static readonly PyNativeType StreamHandler = PyNativeType.DefineUnregistered("StreamHandler", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("StreamHandler", ["stream"], [null], 0,
            a => new PyLoggingHandler(a[0])), args, names, values), value => value is PyLoggingHandler);
    internal static readonly PyNativeType StderrHandler = PyNativeType.DefineUnregistered("_StderrHandler", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("_StderrHandler", ["level"], [0L], 0,
            a => new PyLoggingHandler(null, true) { Level = PyLogging.Level(a[0]) }), args, names, values),
        value => value is PyLoggingHandler { DynamicError: true });
    internal static readonly PyNativeType NullHandler = PyNativeType.DefineUnregistered("NullHandler", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("NullHandler", ["level"], [0L], 0,
            a => new PyLoggingNullHandler(PyLogging.Level(a[0]))), args, names, values),
        value => value is PyLoggingNullHandler);

    static PyLoggingTypes()
    {
        var root = PyBaseObject.Type;
        Filterer.ConfigureExactHierarchy([root], [Filterer, root], []);
        Handler.ConfigureExactHierarchy([Filterer], [Handler, Filterer, root], []);
        Logger.ConfigureExactHierarchy([Filterer], [Logger, Filterer, root], []);
        RootLogger.ConfigureExactHierarchy([Logger], [RootLogger, Logger, Filterer, root], []);
        StreamHandler.ConfigureExactHierarchy([Handler], [StreamHandler, Handler, Filterer, root], []);
        StderrHandler.ConfigureExactHierarchy([StreamHandler], [StderrHandler, StreamHandler, Handler, Filterer, root], []);
        NullHandler.ConfigureExactHierarchy([Handler], [NullHandler, Handler, Filterer, root], []);
    }
}

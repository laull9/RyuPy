// logging 公开的原生类型驻留；真实物理父边与载体接受条件由此统一签发。
namespace RyuPy.Runtime;

internal static class PyLoggingTypes
{
    private static bool AcceptsHandler(object? value) => value is PyLoggingHandler or PyLoggingNullHandler;
    // Filterer 与 Handler 的独立构造、记录过滤与用户子类协议未验证。
    internal static readonly PyNativeType Filterer = new("Filterer", "logging", null,
        value => value is PyLogger || AcceptsHandler(value));
    internal static readonly PyNativeType Handler = new("Handler", "logging", null, AcceptsHandler);
    internal static readonly PyNativeType Logger = new("Logger", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("Logger", ["name", "level"], [null, 0L], 1,
            a => new PyLogger(PyCast.ToStr(a[0]), PyLogging.Level(a[1]))), args, names, values), value => value is PyLogger);
    internal static readonly PyNativeType RootLogger = new("RootLogger", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("RootLogger", ["level"], [null], 1,
            a => new PyLogger("root", PyLogging.Level(a[0]), true)), args, names, values), value => value is PyLogger { IsRoot: true });
    internal static readonly PyNativeType StreamHandler = new("StreamHandler", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("StreamHandler", ["stream"], [null], 0,
            a => new PyLoggingHandler(a[0])), args, names, values), value => value is PyLoggingHandler);
    internal static readonly PyNativeType StderrHandler = new("_StderrHandler", "logging", (args, names, values) =>
        PyOps.CallValue(PyNativeFunctions.Create("_StderrHandler", ["level"], [0L], 0,
            a => new PyLoggingHandler(null, true) { Level = PyLogging.Level(a[0]) }), args, names, values),
        value => value is PyLoggingHandler { DynamicError: true });
    internal static readonly PyNativeType NullHandler = new("NullHandler", "logging", (args, names, values) =>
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

using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLoggingWarningCaptureTests
{
    private static object? Call(object? obj, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(obj, name), args, [], []);

    private static (PyModule Logging, PyModule Warnings) Modules()
    {
        PySystem.Initialize("logging-warning-capture-tests.py", []);
        return (PyModules.Import("logging"), PyModules.Import("warnings"));
    }

    private static void Warn(PyModule warnings, object? message) =>
        Call(warnings, "warn", message, PyNone.Instance, 1000000L);

    [Fact]
    public void RealCaptureRegistrationDoesNotGrantOldHostFactoryOrUnknownReceiver()
    {
        var (logging, warnings) = Modules();
        Assert.DoesNotContain("captureWarnings", PyLogging.CreateAttributes().Keys);
        Assert.Throws<PyAttributeError>(() => warnings.GetAttr("showwarning"));
        Assert.Throws<PyNotImplementedError>(() => warnings.SetAttr("showwarning", PyNone.Instance));

        var previous = PyWarnings.CaptureHook;
        var unbound = new PyLoggingWarningCapture(Assert.IsType<PyFunction>(logging.GetAttr("getLogger")));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(unbound.Function, [true], [], []));
        Assert.Same(previous, PyWarnings.CaptureHook);
        var trap = new ForeignProtocolTrap();
        var wrapper = new PyInstance(new PyClass("CaptureWarningsForeignCarrierControl"), trap);
        var oldGetter = logging.GetAttr("getLogger");
        var oldNull = logging.GetAttr("NullHandler");
        try
        {
            Assert.Throws<PyNotImplementedError>(() => Call(logging, "captureWarnings", trap));
            Assert.Throws<PyNotImplementedError>(() => Call(logging, "captureWarnings", wrapper));
            Assert.Same(previous, PyWarnings.CaptureHook);
            // 注册真实，但两个可能被消费的公开值暂不合法；启用/关闭本身不须读取或调用它们。
            logging.SetAttr("getLogger", trap);
            logging.SetAttr("NullHandler", trap);
            Assert.Same(PyNone.Instance, Call(logging, "captureWarnings", true));
            var redirect = PyWarnings.CaptureHook;
            Assert.NotNull(redirect);
            Call(logging, "captureWarnings", true);
            Assert.Same(redirect, PyWarnings.CaptureHook);
            Call(logging, "captureWarnings", false);
            Assert.Same(previous, PyWarnings.CaptureHook);
            Call(logging, "captureWarnings", false);
            Assert.Same(previous, PyWarnings.CaptureHook);
            Assert.Equal(0, trap.Touches);
        }
        finally
        {
            logging.SetAttr("getLogger", oldGetter);
            logging.SetAttr("NullHandler", oldNull);
            Call(logging, "captureWarnings", false);
        }
    }

    [Fact]
    public void ContextRestoresCurrentHookButDoesNotRestoreSavedSlot()
    {
        var (logging, warnings) = Modules();
        var previous = PyWarnings.CaptureHook;
        Assert.Null(previous);
        try
        {
            var context = PyOps.CallValue(warnings.GetAttr("catch_warnings"), [], ["record"], [true]);
            var records = Assert.IsType<PyList>(Call(context, "__enter__"));
            try
            {
                Call(warnings, "simplefilter", "always");
                Warn(warnings, "before");
                Assert.Single(records.Items);
                Call(logging, "captureWarnings", true);
                Assert.NotNull(PyWarnings.CaptureHook);
                Assert.Same(records, PyWarnings.Records);
            }
            finally { Call(context, "__exit__", PyNone.Instance, PyNone.Instance, PyNone.Instance); }
            Assert.Same(previous, PyWarnings.CaptureHook);
            // context已恢复当前hook，但以前保存槽仍占用；第二次true仍不重新安装。
            Call(logging, "captureWarnings", true);
            Assert.Same(previous, PyWarnings.CaptureHook);
            Call(logging, "captureWarnings", false);
            Call(logging, "captureWarnings", true);
            Assert.NotNull(PyWarnings.CaptureHook);
        }
        finally { Call(logging, "captureWarnings", false); }
        Assert.Same(previous, PyWarnings.CaptureHook);
    }

    [Fact]
    public void ActualFormatPrecedesLiveGetterAndOnlyEmptyHandlersReadNull()
    {
        var (logging, warnings) = Modules();
        var getter = Assert.IsType<PyFunction>(logging.GetAttr("getLogger"));
        var originalNull = logging.GetAttr("NullHandler");
        var logger = Assert.IsType<PyLogger>(Call(logging, "getLogger", "py.warnings"));
        var handlers = logger.GetAttr("handlers");
        var disabled = logger.GetAttr("disabled");
        var previousRules = PyWarningFilters.Enter();
        var text = new CountingText();
        var trap = new ForeignProtocolTrap();
        try
        {
            Call(warnings, "simplefilter", "always");
            logger.SetAttr("handlers", new PyList());
            logger.SetAttr("disabled", true);
            Call(logging, "captureWarnings", true);
            logging.SetAttr("getLogger", trap);
            Assert.Equal("logging.captureWarnings: requires actual native logging.getLogger binding",
                Assert.Throws<PyNotImplementedError>(() => Warn(warnings, text)).PyMessage);
            Assert.Equal(1, text.Calls);
            Assert.Equal(0, trap.Touches);
            logging.SetAttr("getLogger", getter);

            // 实际宿主可改变签名数组；同一公开对象不因此获得权限。
            string oldName = getter.Signature.Names[0];
            try
            {
                getter.Signature.Names[0] = "not_original";
                Assert.Throws<PyNotImplementedError>(() => Warn(warnings, text));
                Assert.Equal(2, text.Calls);
            }
            finally { getter.Signature.Names[0] = oldName; }

            logging.SetAttr("NullHandler", trap);
            Assert.Equal("logging.captureWarnings: requires actual native logging.NullHandler binding",
                Assert.Throws<PyNotImplementedError>(() => Warn(warnings, text)).PyMessage);
            Assert.Equal(3, text.Calls);
            Assert.Equal(0, trap.Touches);
            Assert.Empty(Assert.IsType<PyList>(logger.GetAttr("handlers")).Items);
            logging.SetAttr("NullHandler", originalNull);
            Warn(warnings, text);
            Assert.Equal(4, text.Calls);
            var handler = Assert.IsType<PyLoggingNullHandler>(Assert.Single(Assert.IsType<PyList>(logger.GetAttr("handlers")).Items));
            Assert.Same(originalNull, PyObject.TypeOf(handler));
            logging.SetAttr("NullHandler", trap);
            Warn(warnings, text);
            Assert.Equal(5, text.Calls);
            Assert.Equal(0, trap.Touches);
            Assert.Same(handler, Assert.Single(Assert.IsType<PyList>(logger.GetAttr("handlers")).Items));
        }
        finally
        {
            logging.SetAttr("getLogger", getter);
            logging.SetAttr("NullHandler", originalNull);
            Call(logging, "captureWarnings", false);
            logger.SetAttr("handlers", handlers);
            logger.SetAttr("disabled", disabled);
            PyWarningFilters.Restore(previousRules);
        }
    }

    private sealed class CountingText : PyNativeObject
    {
        internal int Calls;
        public override string TypeName => "CountingText";
        public override object? GetAttr(string name) => throw Missing(name);
        public override string PythonStr() { Calls++; return "text"; }
    }

    private sealed class ForeignProtocolTrap : PyNativeObject, IPyForeignObject
    {
        internal int Touches;
        private Exception Unexpected() { Touches++; return new InvalidOperationException("foreign test protocol must not be called"); }
        public override string TypeName => throw Unexpected();
        public object ForeignType => throw Unexpected();
        public bool IsExceptionClass => throw Unexpected();
        public override object? GetAttr(string name) => throw Unexpected();
        public override void SetAttr(string name, object? value) => throw Unexpected();
        public override void DelAttr(string name) => throw Unexpected();
        public override string PythonRepr() => throw Unexpected();
        public override string PythonStr() => throw Unexpected();
        public object? Invoke(object?[] args, string[] names, object?[] values) => throw Unexpected();
        public object ReadScalar(string kind) => throw Unexpected();
        public object? Item(object? key) => throw Unexpected();
        public void WriteItem(object? key, object? value, bool deleting) => throw Unexpected();
        public IPyIterator Iterate() => throw Unexpected();
        public long Length() => throw Unexpected();
        public bool Truth() => throw Unexpected();
        public long Hash() => throw Unexpected();
        public object Binary(int operation, object? other, bool reverse) => throw Unexpected();
        public bool Compare(int operation, object? other, bool reverse) => throw Unexpected();
        public object RichCompare(int operation, object? other, bool reverse) => throw Unexpected();
        public object Unary(int operation) => throw Unexpected();
        public bool IsInstanceOf(object type) => throw Unexpected();
        public bool Accepts(object? value) => throw Unexpected();
        public bool MatchesException(PyBaseException error) => throw Unexpected();
        public PyStackFrame[] TracebackFrames() => throw Unexpected();
        public void SynchronizeException(PyBaseException error, bool write) => throw Unexpected();
    }
}

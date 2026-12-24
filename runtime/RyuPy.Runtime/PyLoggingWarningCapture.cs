// 原生warnings显示路由；只消费实际登记的logging和warnings，不开放用户替换钩子。
using System;
using System.Numerics;

namespace RyuPy.Runtime;

internal sealed class PyLoggingWarningCapture
{
    // null Saved表示从未/不再保存；保存了默认null hook时，capsule仍是真实非空。
    private sealed record SavedHook(Action<PyWarningMessage>? Value);
    private SavedHook? saved;
    private readonly Action<PyWarningMessage> redirect;
    private readonly PyFunction getLogger;
    private readonly PyCall getterBody;
    private readonly PySignature getterSignature;
    private readonly string[] names;
    private readonly PyParamKind[] kinds;
    private readonly bool[] hasDefault;
    private readonly object?[] defaults;
    private readonly object?[] originalDefaults;
    private Func<PyModule?>? importLogging, importWarnings;

    internal PyLoggingWarningCapture(PyFunction getLogger)
    {
        this.getLogger = getLogger;
        getterBody = getLogger.Body;
        getterSignature = getLogger.Signature;
        names = (string[])getterSignature.Names.Clone();
        kinds = (PyParamKind[])getterSignature.Kinds.Clone();
        hasDefault = (bool[])getterSignature.HasDefault.Clone();
        defaults = getLogger.Defaults;
        originalDefaults = (object?[])defaults.Clone();
        redirect = Emit;
        Function = PyNativeFunctions.Create("captureWarnings", ["capture"], [null], 1, a =>
        {
            Set(a[0]);
            return null;
        });
    }

    internal PyFunction Function { get; }
    internal void BindLogging(Func<PyModule?> import) => importLogging = import;
    internal void BindWarnings(Func<PyModule?> import) => importWarnings = import;

    private static PyNotImplementedError Unsupported(string reason) =>
        new("logging.captureWarnings: " + reason);

    private PyModule RequireModules()
    {
        if (importLogging?.Invoke() is not { } logging || importWarnings?.Invoke() is null)
            throw Unsupported("requires actual native logging and warnings registrations");
        return logging;
    }

    private void Set(object? value)
    {
        // 不试跑未知对象的__bool__/__len__/repr；普通标量按原生真值判据。
        if (value is not (null or PyNone or bool or int or long or BigInteger or double or string))
            throw Unsupported("requires ordinary scalar capture argument");
        bool capture = PyOps.Truthy(value);
        _ = RequireModules();
        if (capture)
        {
            if (saved is not null) return;
            saved = new SavedHook(PyWarnings.CaptureHook);
            PyWarnings.CaptureHook = redirect;
        }
        else if (saved is { } prior)
        {
            PyWarnings.CaptureHook = prior.Value;
            saved = null;
        }
    }

    private static bool HasBinding(PyModule module, string name, object expected)
    {
        try { return ReferenceEquals(module.GetAttr(name), expected); }
        catch (PyAttributeError) { return false; }
    }

    private bool OwnsGetter(PyModule module)
    {
        // 先核实际公开绑定及原生定义；宿主可改数组内容，未证冷反射状态不消费。
        if (!HasBinding(module, "getLogger", getLogger)
            || !ReferenceEquals(getLogger.Body, getterBody)
            || !ReferenceEquals(getLogger.Signature, getterSignature)
            || !ReferenceEquals(getLogger.Defaults, defaults)
            || PyFunctionDefaults.TryGet(defaults, out _))
            return false;
        if (getterSignature.Names.Length != names.Length || getterSignature.Kinds.Length != kinds.Length
            || getterSignature.HasDefault.Length != hasDefault.Length || defaults.Length != originalDefaults.Length)
            return false;
        for (int i = 0; i < names.Length; i++)
            if (!string.Equals(getterSignature.Names[i], names[i], StringComparison.Ordinal)) return false;
        for (int i = 0; i < kinds.Length; i++)
            if (getterSignature.Kinds[i] != kinds[i]) return false;
        for (int i = 0; i < hasDefault.Length; i++)
            if (getterSignature.HasDefault[i] != hasDefault[i]) return false;
        for (int i = 0; i < defaults.Length; i++)
            if (!ReferenceEquals(defaults[i], originalDefaults[i])) return false;
        return true;
    }

    private void Emit(PyWarningMessage record)
    {
        // 新hook不额外格式化未证外来异常或provider；旧Warn/default/record合约不变。
        if (PyProvider.Current is not null || record.Message.ForeignObject is not null
            || record.Message.PythonClass?.ForeignClass is not null)
            throw Unsupported("foreign warning display is not supported");
        // 真实message格式化先于看logger、其level/disabled或handler列表。
        string text = PyWarnings.FormatHeader(record);
        PyModule module = RequireModules();
        if (!OwnsGetter(module))
            throw Unsupported("requires actual native logging.getLogger binding");
        if (PyOps.CallValue(getLogger, ["py.warnings"], [], []) is not PyLogger logger)
            throw Unsupported("requires actual native Logger");
        if (logger.GetAttr("handlers") is not PyList handlers)
            throw Unsupported("requires actual native Logger handlers");
        // 只在自己的handlers为空时读NullHandler；祖先/lastResort和非空handler仍走原Logger分派。
        if (handlers.Count == 0)
        {
            if (!HasBinding(module, "NullHandler", PyLoggingTypes.NullHandler))
                throw Unsupported("requires actual native logging.NullHandler binding");
            if (PyLoggingTypes.NullHandler.Invoke([], [], []) is not PyLoggingNullHandler handler)
                throw Unsupported("requires actual native NullHandler");
            PyOps.CallValue(logger.GetAttr("addHandler"), [handler], [], []);
        }
        // 固定现有3.12消息协议；普通已验handler继续走原格式、传播和错误处理。
        PyOps.CallValue(logger.GetAttr("warning"), [text], [], []);
    }
}

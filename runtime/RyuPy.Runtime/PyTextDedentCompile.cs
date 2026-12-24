// 有限冷来源见证：dedent与原生warning匹配复用实际登记的native compile，不试跑用户代理。
using System;

namespace RyuPy.Runtime;

internal sealed class PyTextDedentCompile
{
    private readonly PyFunction function;
    private readonly PyCall body;
    private readonly PySignature signature;
    private readonly string[] names;
    private readonly PyParamKind[] kinds;
    private readonly bool[] hasDefault;
    private readonly object?[] defaults;
    private readonly string[] originalNames;
    private readonly PyParamKind[] originalKinds;
    private readonly bool[] originalHasDefault;
    private readonly object?[] originalDefaults;
    private static readonly string[] PrivateBackends =
        ["_compile", "_compiler", "_parser", "_cache", "_cache2", "_MAXCACHE", "_MAXCACHE2", "_compile_template"];

    // 必须在实际re字典登记时捕获；数组内容可由CLR宿主改变，不能只守readonly引用。
    internal PyTextDedentCompile(PyFunction function)
    {
        this.function = function; body = function.Body; signature = function.Signature;
        names = signature.Names; kinds = signature.Kinds; hasDefault = signature.HasDefault;
        defaults = function.Defaults;
        originalNames = (string[])names.Clone(); originalKinds = (PyParamKind[])kinds.Clone();
        originalHasDefault = (bool[])hasDefault.Clone(); originalDefaults = (object?[])defaults.Clone();
    }

    internal bool Supports(PyModule re) => Supports(re, "MULTILINE", 8L);

    internal bool SupportsWarnings(PyModule re, bool message)
    {
        // warnings的module pattern 使用真正默认flags，无须读取I；空pattern由调用方不进入这里。
        try { return Supports(re, message ? "I" : null, 2L); }
        catch (PyAttributeError) { return false; }
    }

    private bool Supports(PyModule re, string? flagName, long flagValue)
    {
        // 源码成功导入不应反向收窄旧API；此分支不读取源码compile或私有后端。
        if (!re.IsNativeRegistration) return false;
        object?[] currentDefaults = function.Defaults;
        bool reflected = PyFunctionDefaults.TryGet(currentDefaults, out _);
        if (!ReferenceEquals(re.GetAttr("compile"), function)
            || flagName is not null && (re.GetAttr(flagName) is not long flags || flags != flagValue)
            || !ReferenceEquals(function.Body, body) || !ReferenceEquals(function.Signature, signature)
            || !ReferenceEquals(signature.Names, names) || !ReferenceEquals(signature.Kinds, kinds)
            || !ReferenceEquals(signature.HasDefault, hasDefault)
            || !reflected && !ReferenceEquals(currentDefaults, defaults))
            return false;
        // dedent与warning message传两个实参，warning module使用真实默认值；
        // 冷状态的专属数组替换可保留资格，仍核对所有宿主可写数组的原始内容。
        if (names.Length != originalNames.Length || kinds.Length != originalKinds.Length
            || hasDefault.Length != originalHasDefault.Length || currentDefaults.Length != originalDefaults.Length)
            return false;
        for (int index = 0; index < names.Length; index++)
            if (!string.Equals(names[index], originalNames[index], StringComparison.Ordinal)) return false;
        for (int index = 0; index < kinds.Length; index++)
            if (kinds[index] != originalKinds[index]) return false;
        for (int index = 0; index < hasDefault.Length; index++)
            if (hasDefault[index] != originalHasDefault[index]) return false;
        for (int index = 0; index < currentDefaults.Length; index++)
            if (!ReferenceEquals(currentDefaults[index], originalDefaults[index])) return false;
        foreach (string name in PrivateBackends)
        {
            // native re原来没有这些键；挂载任何值均是新API的明确负门，不调用该值。
            try { re.GetAttr(name); return false; }
            catch (PyAttributeError) { }
        }
        return true;
    }

    internal PyRegexPattern Compile(string pattern) =>
        (PyRegexPattern)PyOps.CallValue(function, [pattern, 8L], [], [])!;

    internal PyRegexPattern CompileWarningPattern(string pattern, bool message) =>
        (PyRegexPattern)PyOps.CallValue(function, message ? [pattern, 2L] : [pattern], [], [])!;
}

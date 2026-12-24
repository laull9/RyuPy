using System;
using System.Collections.Generic;
using System.Numerics;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

/// <summary>有限warnings过滤器：六种action、类别/行匹配、重复抑制；修改过滤器即清除旧版本缓存。</summary>
internal static class PyWarningFilters
{
    internal sealed record Rule(string Action, object Category, BigInteger Line, string? Module = null,
        PyRegexPattern? MessagePattern = null, PyRegexPattern? ModulePattern = null);
    private static List<Rule> _rules = Defaults();
    private static readonly HashSet<object> Registry = new(PyKeyComparer.Instance);
    // 仅新来源协议使用真实环境弱键；换过滤版本整体换表，不永久根住Instance字典。
    private sealed class EnvironmentRegistry
    {
        internal readonly HashSet<object> Keys = new(PyKeyComparer.Instance);
    }
    private static ConditionalWeakTable<object, EnvironmentRegistry> Environments = new();

    private static void Invalidate()
    {
        Registry.Clear();
        Environments = new();
    }

    private static List<Rule> Defaults() =>
    [
        new("default", PyType.Get("DeprecationWarning"), 0, "__main__"),
        new("ignore", PyType.Get("DeprecationWarning"), 0),
        new("ignore", PyType.Get("PendingDeprecationWarning"), 0),
        new("ignore", PyType.Get("ImportWarning"), 0),
        new("ignore", PyType.Get("ResourceWarning"), 0),
    ];

    internal static bool IsCategory(object? category) => category switch
    {
        PyType type => PyExceptionHierarchy.IsSubclass(type.Name, "Warning"),
        PyClass cls => cls.IsSubclassOfBuiltin("Warning"),
        _ => false,
    };

    internal static bool Matches(object actual, object expected) => (actual, expected) switch
    {
        (PyType a, PyType b) => PyExceptionHierarchy.IsSubclass(a.Name, b.Name),
        (PyClass a, PyType b) => a.IsSubclassOfBuiltin(b.Name),
        (PyClass a, PyClass b) => a.IsSubclassOf(b),
        _ => false,
    };

    internal static void Simple(object? action, object? category, object? line, object? append)
    {
        if (action is not string text || text is not ("default" or "error" or "ignore" or "always" or "module" or "once"))
            throw new PyAssertionError("invalid action: " + PyRepr.Repr(action));
        if (!IsCategory(category)) throw new PyAssertionError("category must be a Warning subclass");
        // simplefilter的lineno要求int，而非任意__index__对象。
        if (line is not (long or int or bool or BigInteger))
            throw new PyAssertionError("lineno must be an int >= 0");
        BigInteger lineNumber = PyInt.ToBigInteger(line!);
        if (lineNumber.Sign < 0) throw new PyAssertionError("lineno must be an int >= 0");
        Add(new Rule(text, category!, lineNumber), append);
    }

    internal static void Filter(object?[] args, PyTextDedentCompile compile, Func<PyModule?> importRe)
    {
        // 保标准实际的验证顺序；首次只接受现有普通载体，不试跑未知类型/外来对象的协议。
        RejectForeign(args[0], "action");
        // 仅普通标量的非法action安全repr；未知复合对象可能执行自定义repr或持有外部值。
        if (args[0] is not (string or null or PyNone or PyNotImplemented or bool or int or long
            or BigInteger or double or PyComplex or PyBytes or PyByteArray))
            throw Unsupported("requires ordinary string action");
        if (args[0] is not string action || action is not ("default" or "error" or "ignore" or "always" or "module" or "once"))
            throw new PyAssertionError("invalid action: " + PyRepr.Repr(args[0]));
        string message = FilterString(args[1], "message");
        object? category = args[2];
        RejectForeign(category, "category");
        if (category is not (PyType or PyClass or PyNativeType))
            throw new PyAssertionError("category must be a class");
        if (!IsCategory(category)) throw new PyAssertionError("category must be a Warning subclass");
        string module = FilterString(args[3], "module");
        RejectForeign(args[4], "lineno");
        if (args[4] is not (long or int or bool or BigInteger))
            throw new PyAssertionError("lineno must be an int >= 0");
        BigInteger line = PyInt.ToBigInteger(args[4]!);
        if (line.Sign < 0) throw new PyAssertionError("lineno must be an int >= 0");
        if (line > long.MaxValue) throw Unsupported("lineno exceeds native range");

        PyRegexPattern? messagePattern = null, modulePattern = null;
        // 两个空pattern不import、不读re/I/defaults，也不扩大未证re来源。
        if (message.Length != 0 || module.Length != 0)
        {
            PyModule? re = importRe();
            if (re is null || !compile.SupportsWarnings(re, message.Length != 0))
                throw Unsupported("requires actual native re.compile bindings");
            // 先完整编译两个实际 pattern，再更新唯一列表/registry，无部分有效的新规则。
            if (message.Length != 0) messagePattern = compile.CompileWarningPattern(message, true);
            if (module.Length != 0) modulePattern = compile.CompileWarningPattern(module, false);
        }
        // 与普通append求真顺序相同：两个合法pattern准备完成后，才消费append。
        RejectForeign(args[5], "append");
        Add(new Rule(action, category!, line, MessagePattern: messagePattern, ModulePattern: modulePattern), args[5]);
    }

    private static PyNotImplementedError Unsupported(string reason) =>
        new("warnings.filterwarnings: " + reason);

    // 只看真实载体，不读外部类型、属性或真值；逐参数验证，保前序普通错误的优先级。
    private static void RejectForeign(object? value, string parameter)
    {
        if (value is IPyForeignObject or PyInstance { ForeignInstance: not null }
            or PyClass { ForeignClass: not null } or PyBaseException { ForeignObject: not null }
            or PyModule { ForeignObject: not null })
            throw Unsupported("foreign " + parameter);
    }

    private static string FilterString(object? value, string parameter)
    {
        RejectForeign(value, parameter);
        if (value is string text) return text;
        if (PyStringLayout.TryGet(value, out _))
            throw Unsupported("requires ordinary string arguments");
        throw new PyAssertionError(parameter + " must be a string");
    }

    private static bool SamePattern(PyRegexPattern? left, PyRegexPattern? right) =>
        ReferenceEquals(left, right) || left is not null && right is not null
            && left.Pattern == right.Pattern && left.Flags == right.Flags;

    private static bool SameRule(Rule left, Rule right) =>
        left.Action == right.Action && Equals(left.Category, right.Category) && left.Line == right.Line
            && left.Module == right.Module && SamePattern(left.MessagePattern, right.MessagePattern)
            && SamePattern(left.ModulePattern, right.ModulePattern);

    private static void Add(Rule rule, object? append)
    {
        // append的真实真值可执行用户回调；先求值再读取当时的规则列表。
        bool atEnd = PyOps.Truthy(append);
        int index = _rules.FindIndex(previous => SameRule(previous, rule));
        if (atEnd)
        {
            if (index < 0) _rules.Add(rule);
        }
        else
        {
            if (index >= 0) _rules.RemoveAt(index);
            _rules.Insert(0, rule);
        }
        // 重复append也使旧warning registry失效；沿用原环境/legacy版本存储。
        Invalidate();
    }

    // catch_warnings恢复规则列表，不恢复warning registry的旧版本。
    internal static List<Rule> Enter()
    {
        List<Rule> previous = _rules;
        _rules = new List<Rule>(_rules);
        Invalidate();
        return previous;
    }
    internal static void Restore(List<Rule> previous)
    {
        _rules = previous;
        Invalidate();
    }

    internal static string Action(object? text, object category, string module, int line)
    {
        string action = Select(text, category, module, line);
        if (action is "ignore" or "error" or "always") return action;
        // 非Warning message本身就是去重键，不先str；仅抑制动作才需要Python哈希/相等。
        // 固定CPython 3.12的warn以模块registry处理once；warn_explicit的全局once不在本实现范围。
        var key = new PyTuple([action, text, category, module,
            (long)(action == "default" ? line : 0)]);
        return Registry.Add(key) ? "always" : "ignore";
    }

    internal static string ActionKnown(object? text, object category, string module, int line, object environment)
    {
        string action = Select(text, category, module, line);
        // 保有限原message合同：always/ignore/error不提前hash任意message。
        if (action is "ignore" or "error" or "always") return action;
        var keys = Environments.GetValue(environment, static _ => new EnvironmentRegistry()).Keys;
        if (!keys.Add(new PyTuple([text, category, (long)line]))) return "ignore";
        if (action == "default") return "always";
        // CP3.12的warn在该环境中让module/once共用二元altkey；不含action/可变name。
        return keys.Add(new PyTuple([text, category])) ? "always" : "ignore";
    }

    private static bool MatchPattern(PyRegexPattern? pattern, object? text) =>
        pattern is null || pattern.Apply("match", PyRegex.Subject(text), 0, int.MaxValue) is not PyNone;

    private static string Select(object? text, object category, string module, int line)
    {
        foreach (Rule rule in _rules)
        {
            if (rule.MessagePattern is null && rule.ModulePattern is null)
            {
                // 原simplefilter/default的快速分支，不构造正则对象、不改变plain module精确语义。
                if (Matches(category, rule.Category) && (rule.Line == 0 || rule.Line == line)
                    && (rule.Module is null || rule.Module == module)) return rule.Action;
                continue;
            }
            // CP先匹配原消息、再实际模块；两个regex均求值，不由类别或首个false隐藏错误。
            bool matchesMessage = MatchPattern(rule.MessagePattern, text);
            bool matchesModule = MatchPattern(rule.ModulePattern, module);
            bool matchesCategory = Matches(category, rule.Category);
            if (matchesMessage && matchesModule && matchesCategory && (rule.Line == 0 || rule.Line == line))
                return rule.Action;
        }
        return "default";
    }
}

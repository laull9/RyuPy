using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyWarningFilterPatternTests
{
    private static PyModule Warnings()
    {
        PySystem.Initialize("warning-filter-pattern-tests.py", []);
        return PyModules.Import("warnings");
    }

    private static object? Call(PyModule module, string name, params object?[] args) =>
        PyOps.CallValue(module.GetAttr(name), args, [], []);

    // 取实际规则列表，不新增Python公开快照/可写入口；仅在独立去重断言中消费。
    private static List<PyWarningFilters.Rule> Rules()
    {
        var previous = PyWarningFilters.Enter();
        PyWarningFilters.Restore(previous);
        return previous;
    }

    [Fact]
    public void DuplicateAfterPurgeUsesActualPatternKeyAndInvalidatesActualRegistry()
    {
        var warnings = Warnings();
        var re = PyModules.Import("re");
        var previous = PyWarningFilters.Enter();
        try
        {
            object category = PyType.Get("Warning");
            object actualCategory = PyType.Get("UserWarning");
            object environment = new();
            Call(warnings, "simplefilter", "always");
            Call(warnings, "filterwarnings", "default", "x", category, "module");
            var first = Assert.IsType<PyRegexPattern>(Call(re, "compile", "x", 2L));
            var rules = Rules();
            var rule = Assert.Single(rules.Where(r => r.MessagePattern is not null));
            Assert.Same(first, rule.MessagePattern);
            Assert.Equal("module", rule.ModulePattern!.Pattern);
            Assert.Equal(34, rule.MessagePattern!.Flags);
            Assert.Equal(32, rule.ModulePattern.Flags);

            Assert.Equal("always", PyWarningFilters.ActionKnown("X", actualCategory, "module_tail", 3, environment));
            Assert.Equal("ignore", PyWarningFilters.ActionKnown("X", actualCategory, "module_tail", 3, environment));
            Call(re, "purge");
            var fresh = Assert.IsType<PyRegexPattern>(Call(re, "compile", "x", 2L));
            Assert.NotSame(first, fresh);
            Call(warnings, "filterwarnings", "default", "x", category, "module", 0L, true);
            // 重复append仍作真实invalidate，不靠读取Rules()触发。
            Assert.Equal("always", PyWarningFilters.ActionKnown("X", actualCategory, "module_tail", 3, environment));
            Assert.Equal("ignore", PyWarningFilters.ActionKnown("X", actualCategory, "module_tail", 3, environment));
            var same = Assert.Single(Rules().Where(r => r.MessagePattern is not null));
            Assert.Same(first, same.MessagePattern);

            Call(warnings, "filterwarnings", "default", "x", category, "module");
            var replaced = Assert.Single(Rules().Where(r => r.MessagePattern is not null));
            Assert.Same(fresh, replaced.MessagePattern);
            Assert.Same(replaced, Rules()[0]);
        }
        finally { PyWarningFilters.Restore(previous); }
    }

    [Fact]
    public void InvalidSecondPatternDoesNotCommitRuleOrInvalidateRegistry()
    {
        var warnings = Warnings();
        var previous = PyWarningFilters.Enter();
        try
        {
            object category = PyType.Get("UserWarning");
            object environment = new();
            Call(warnings, "simplefilter", "default");
            Assert.Equal("always", PyWarningFilters.ActionKnown("repeat", category, "module", 7, environment));
            Assert.Equal("ignore", PyWarningFilters.ActionKnown("repeat", category, "module", 7, environment));
            Assert.Throws<PyRegexError>(() =>
                Call(warnings, "filterwarnings", "ignore", "repeat", category, "["));
            // 失败编译不改变旧规则/registry，先实际验证再读取列表。
            Assert.Equal("ignore", PyWarningFilters.ActionKnown("repeat", category, "module", 7, environment));
            Assert.Empty(Rules().Where(r => r.MessagePattern is not null || r.ModulePattern is not null));
        }
        finally { PyWarningFilters.Restore(previous); }
    }

    [Fact]
    public void ReboundCompileAndIStayUncertifiedButEmptyAndModuleOnlyDoNotReadUnneededBindings()
    {
        var warnings = Warnings();
        var re = PyModules.Import("re");
        var originalCompile = re.GetAttr("compile");
        var originalFlag = re.GetAttr("I");
        var previous = PyWarningFilters.Enter();
        int calls = 0;
        var replacement = PyNativeFunctions.Create("compile", ["pattern", "flags"], [null, 0L], 1,
            _ => { calls++; return PyRegex.Compile("x"); });
        try
        {
            re.SetAttr("compile", replacement);
            Assert.Throws<PyNotImplementedError>(() => Call(warnings, "filterwarnings", "ignore", "x"));
            Assert.Equal(0, calls);
            Call(warnings, "filterwarnings", "ignore");
            Assert.Equal(0, calls);
            re.SetAttr("compile", originalCompile);
            re.SetAttr("I", 0L);
            Call(warnings, "filterwarnings", "ignore", "", PyType.Get("Warning"), "module");
            Assert.Throws<PyNotImplementedError>(() => Call(warnings, "filterwarnings", "ignore", "x"));
            Assert.Equal("ignore", PyWarningFilters.Action("anything", PyType.Get("UserWarning"), "module_tail", 5));
            Assert.Throws<PyAttributeError>(() => warnings.GetAttr("filters"));
            Assert.Throws<PyNotImplementedError>(() => warnings.SetAttr("filters", new PyList([])));
        }
        finally
        {
            re.SetAttr("compile", originalCompile);
            re.SetAttr("I", originalFlag);
            PyWarningFilters.Restore(previous);
        }
    }

    [Fact]
    public void NativeRegistrationReceiptNeverFollowsReplacedRegistration()
    {
        const string name = "warning_filter_native_receipt_control";
        var member = new Dictionary<string, object?> { ["value"] = 1L };
        PyModules.RegisterNative(name, member);
        var first = PyModules.CaptureRegisteredNativeImport(name);
        PyModule original = Assert.IsType<PyModule>(first());
        Assert.Equal(1L, original.GetAttr("value"));
        // 相同公开字典/值、同名且native，不等于原实际注册。该控制不触碰真实re。
        PyModules.RegisterNative(name, member);
        Assert.Null(first());
        var second = PyModules.CaptureRegisteredNativeImport(name);
        Assert.Null(second()); // 仍缓存的是原登记对象，不能借新登记冒领。
    }
}

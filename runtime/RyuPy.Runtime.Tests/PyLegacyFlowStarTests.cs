// 真实 Legacy 模块的发布收据必须与实际初始化代际、公开写序和导出键一致。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyLegacyFlowStarTests
{
    private static Dictionary<string, object?> Register(string name, Action<Dictionary<string, object?>> body)
    {
        var fields = new Dictionary<string, object?>();
        PyModules.RegisterSourceLocated(name, "", "unit.py", 1, SourceImportFixture.Location(name, false),
            false, false, () => { fields.Clear(); body(fields); },
            key => fields.TryGetValue(key, out var value) ? value : throw new PyAttributeError(key),
            (_, key, value) => fields[key] = value);
        return fields;
    }

    [Fact]
    public void OpensActualGenerationAndRebindsOnlyCurrentValue()
    {
        string source = SourceImportFixture.Unique(), target = SourceImportFixture.Unique();
        object first = new(), next = new();
        int attempts = 0;
        Register(source, fields =>
        {
            PyModules.OpenFlowStar(source);
            if (++attempts == 1)
            {
                fields["discard"] = 1L;
                PyModules.RecordFlowStar(source, "discard");
                throw new PyValueError("retry");
            }
            fields["a"] = first;
            PyModules.RecordFlowStar(source, "a");
            fields["b"] = PyNone.Instance;
            PyModules.RecordFlowStar(source, "b");
            fields["a"] = next;
            PyModules.RecordFlowStar(source, "a");
        });
        Assert.Throws<PyValueError>(() => PyModules.Import(source));
        Assert.False(SourceImportFixture.Cached(source));
        var targetFields = Register(target, _ =>
            PyModules.ImportFlowStar(target, source, "", false, ["a", "b"]));
        PyModules.Import(target);
        Assert.Equal(2, attempts);
        Assert.Equal(["a", "b"], targetFields.Keys.ToArray());
        Assert.Same(next, targetFields["a"]);
        Assert.Same(PyNone.Instance, targetFields["b"]);
        Assert.Same(PyModules.Import(source).GetAttr("a"), targetFields["a"]);
    }

    [Theory]
    [InlineData("reverse")]
    [InlineData("early-setattr")]
    [InlineData("missing")]
    [InlineData("extra")]
    [InlineData("old")]
    [InlineData("no-receipt")]
    [InlineData("reentry")]
    [InlineData("all")]
    public void RejectsBeforeTargetPublication(string change)
    {
        string source = SourceImportFixture.Unique(), target = SourceImportFixture.Unique();
        Register(source, fields =>
        {
            if (change != "no-receipt") PyModules.OpenFlowStar(source);
            if (change == "reentry") PyModules.Import(source);
            if (change == "early-setattr")
            {
                // 模块真实公开写入早于静态槽写，禁止凭最终键集合授权。
                // reentry 单独受保护；此处经当前实际缓存的公开 setter。
                Assert.True(PyModules.TryCached(source, out var cached));
                cached!.SetAttr("b", 8L);
            }
            foreach (string key in change == "reverse" ? new[] {"b","a"} : new[] {"a","b"})
            {
                fields[key] = 1L;
                if (change != "no-receipt") PyModules.RecordFlowStar(source,key);
            }
            if (change == "missing") fields.Remove("b");
            if (change == "extra")
            {
                fields["added"] = 1L;
                PyModules.RecordFlowStar(source,"added");
            }
            if (change == "all") fields["__all__"] = new PyList(["a","b"]);
        });
        var targetFields = Register(target, _ =>
        {
            if (change == "old") PyModules.ImportStar(target, source, "", false, ["a","b"]);
            else PyModules.ImportFlowStar(target, source, "", false, ["a","b"]);
        });
        Assert.Throws<PyNotImplementedError>(() => PyModules.Import(target));
        Assert.Empty(targetFields);
        Assert.False(SourceImportFixture.Cached(target));
    }
}

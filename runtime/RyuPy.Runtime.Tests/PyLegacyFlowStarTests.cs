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
    [Theory]
    [InlineData(false, false, true)]
    [InlineData(false, true, false)]
    [InlineData(true, false, false)]
    [InlineData(true, true, true)]
    public void HiddenModeMustMatchActualOpening(bool openHidden, bool importHidden, bool passes)
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        Register(source, fields =>
        {
            if (openHidden) PyModules.OpenHiddenFlowStar(source);
            else PyModules.OpenFlowStar(source);
            fields["a"] = 1L;
            PyModules.RecordFlowStar(source,"a");
        });
        var result=Register(target, _ =>
        {
            if (importHidden) PyModules.ImportHiddenFlowStar(target,source,"",false,["a"]);
            else PyModules.ImportFlowStar(target,source,"",false,["a"]);
        });
        if (passes) { PyModules.Import(target); Assert.Equal(1L,result["a"]); }
        else { Assert.Throws<PyNotImplementedError>(() => PyModules.Import(target)); Assert.Empty(result); }
    }

    [Theory]
    [InlineData(false,"__dir__",true)]
    [InlineData(true,"__ordinary_hidden__",true)]
    [InlineData(true,"__dir__",false)]
    [InlineData(true,"__spec__",false)]
    [InlineData(true,"__name__",false)]
    [InlineData(true,"__builtins__",false)]
    public void RealExternalWritesOnlyRestrictNewMode(bool hidden,string key,bool passes)
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        Register(source, fields =>
        {
            if (hidden) PyModules.OpenHiddenFlowStar(source);
            else PyModules.OpenFlowStar(source);
            fields["a"] = 1L;
            PyModules.RecordFlowStar(source,"a");
        });
        PyModules.Import(source).SetAttr(key,PyNone.Instance);
        var result=Register(target, _ =>
        {
            if (hidden) PyModules.ImportHiddenFlowStar(target,source,"",false,["a"]);
            else PyModules.ImportFlowStar(target,source,"",false,["a"]);
        });
        if (passes) { PyModules.Import(target); Assert.Equal(1L,result["a"]); }
        else { Assert.Throws<PyNotImplementedError>(() => PyModules.Import(target)); Assert.Empty(result); }
    }

    [Fact]
    public void FailedGenerationProtocolReceiptDoesNotPoisonFreshSource()
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        int attempts=0;
        Register(source, fields =>
        {
            PyModules.OpenHiddenFlowStar(source);
            fields["a"]=++attempts;
            PyModules.RecordFlowStar(source,"a");
            if (attempts==1)
            {
                Assert.True(PyModules.TryCached(source,out var current));
                current!.SetAttr("__dir__",PyNone.Instance);
                throw new PyValueError("discard protocol receipt");
            }
        });
        Assert.Throws<PyValueError>(() => PyModules.Import(source));
        Assert.False(SourceImportFixture.Cached(source));
        var result=Register(target,_=>PyModules.ImportHiddenFlowStar(target,source,"",false,["a"]));
        PyModules.Import(target);
        Assert.Equal(2,result["a"]);
        Assert.Equal(2,attempts);
    }

    [Theory]
    [InlineData("annotation","annotation",true)]
    [InlineData("annotation","hidden",false)]
    [InlineData("annotation","ordinary",false)]
    [InlineData("ordinary","annotation",false)]
    [InlineData("hidden","annotation",false)]
    public void AnnotationModeRequiresItsOwnGenerationReceipt(string opened,string consumed,bool passes)
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        var metadata=new PyDict();
        Register(source, fields =>
        {
            if (opened=="annotation") PyModules.OpenAnnotationFlowStar(source);
            else if (opened=="hidden") PyModules.OpenHiddenFlowStar(source);
            else PyModules.OpenFlowStar(source);
            // 合成字典直接写入，不是公开键或外部元数据变更。
            fields["__annotations__"]=metadata;
            fields["value"]=1L;
            PyModules.RecordFlowStar(source,"value");
        });
        var result=Register(target,_=>
        {
            if (consumed=="annotation") PyModules.ImportAnnotationFlowStar(target,source,"",false,["value"]);
            else if (consumed=="hidden") PyModules.ImportHiddenFlowStar(target,source,"",false,["value"]);
            else PyModules.ImportFlowStar(target,source,"",false,["value"]);
        });
        if (passes) {
            PyModules.Import(target);
            Assert.Equal(["value"],result.Keys.ToArray());
            Assert.Same(metadata,PyModules.Import(source).GetAttr("__annotations__"));
        }
        else { Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(target)); Assert.Empty(result); }
    }

    [Theory]
    [InlineData("__annotations__")]
    [InlineData("__dir__")]
    [InlineData("__all__")]
    [InlineData("unbound_annotation")]
    public void AnnotationModeRejectsActualExternalProtocolOrPreviouslyUnpublishedKey(string key)
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        Register(source, fields =>
        {
            PyModules.OpenAnnotationFlowStar(source);
            fields["__annotations__"]=new PyDict();
            fields["value"]=1L;
            PyModules.RecordFlowStar(source,"value");
        });
        PyModules.Import(source).SetAttr(key,PyNone.Instance);
        var result=Register(target,_=>PyModules.ImportAnnotationFlowStar(target,source,"",false,["value"]));
        Assert.Throws<PyNotImplementedError>(()=>PyModules.Import(target));
        Assert.Empty(result);
        Assert.False(SourceImportFixture.Cached(target));
    }

    [Fact]
    public void AnnotationModeFailureDiscardsActualProtocolAndOnlyPublishesNewGeneration()
    {
        string source=SourceImportFixture.Unique(), target=SourceImportFixture.Unique();
        int attempts=0;
        Register(source,fields=>
        {
            PyModules.OpenAnnotationFlowStar(source);
            fields["__annotations__"]=new PyDict();
            fields["value"]=++attempts;
            PyModules.RecordFlowStar(source,"value");
            if (attempts==1)
            {
                Assert.True(PyModules.TryCached(source,out var current));
                current!.SetAttr("__annotations__",PyNone.Instance);
                throw new PyValueError("retry");
            }
        });
        Assert.Throws<PyValueError>(()=>PyModules.Import(source));
        Assert.False(SourceImportFixture.Cached(source));
        var result=Register(target,_=>PyModules.ImportAnnotationFlowStar(target,source,"",false,["value"]));
        PyModules.Import(target);
        Assert.Equal(["value"],result.Keys.ToArray());
        Assert.Equal(2,result["value"]);
        Assert.Equal(2,attempts);
    }
}

// 即使名称和 getter 相同，新注册或失败重试的模块也不能复用先前发出的替换类凭证。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyImportedDataclassTemplateTests
{
    [Fact]
    public void DemandLiveRegistryObjectNotJustModuleNameGetterAndCache()
    {
        string name = "linked_template_" + Guid.NewGuid().ToString("N");
        PyModuleGet getter = _ => PyNone.Instance;
        var origin = (ModuleExecutionSource)PyTraceback.CreateModuleExecutionSourceWithCode(
            PyTraceback.CreateCodeSource(name, "source.py", getter), null);
        PyModules.TemplateExecution? during = null;
        Assert.Null(PyModules.TemplateModule(origin, 1));
        PyModules.Register(name, "", "source.py", () => during = PyModules.TemplateModule(origin, 1), getter, (_, _, _) => { });
        var module = PyModules.Import(name);
        Assert.NotNull(during);
        Assert.Equal(during, PyModules.TemplateModule(origin, 2));
        Assert.Null(PyModules.TemplateModule(origin, 1));
        PyModules.Register(name, "", "source.py", () => { }, getter, (_, _, _) => { });
        var after = PyModules.TemplateModule(origin, 2);
        Assert.NotNull(after);
        Assert.Same(module, after.Value.Module);
        Assert.NotEqual(during, after);
        Assert.NotSame(during.Value.Registration, after.Value.Registration);
    }

    [Fact]
    public void FailureRemovesReceiverAndRetryCreatesNewProof()
    {
        string name = "retry_template_" + Guid.NewGuid().ToString("N");
        PyModuleGet get = _ => PyNone.Instance;
        var origin = (ModuleExecutionSource)PyTraceback.CreateModuleExecutionSourceWithCode(
            PyTraceback.CreateCodeSource(name, "retry.py", get), null);
        PyModules.TemplateExecution? failed = null;
        bool fail = true;
        PyModules.Register(name, "", "retry.py", () => {
            if (fail) { failed = PyModules.TemplateModule(origin, 1); throw new PyValueError("retry"); }
        }, get, (_, _, _) => { });
        Assert.Throws<PyValueError>(() => PyModules.Import(name));
        Assert.NotNull(failed);
        Assert.Null(PyModules.TemplateModule(origin, 0));
        fail = false;
        var current = PyModules.Import(name);
        var active = PyModules.TemplateModule(origin, 2);
        Assert.NotNull(active);
        Assert.NotSame(failed.Value.Module, current);
        Assert.Same(failed.Value.Registration, active.Value.Registration);
        Assert.NotEqual(failed, active);
    }
}

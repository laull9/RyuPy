// 带相同编译来源和签名的不同执行不能共用顶层函数票据。原地执行、分离实例、重试和重绑各自观测。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedInstanceFunctionTests
{
    [Fact]
    public void FailedSuccessfulAndManualExecutionsOfOneCodeDoNotShareAReceipt()
    {
        string n = "linked_instance_" + Guid.NewGuid().ToString("N");
        object code = PyTraceback.CreateCodeSource(n, "defs.py", null);
        var sig = PySignature.Create("method", [], [], []);
        PyOps.FunctionDefinitionWithSource(sig, "method", 2, code);
        var values = new List<PyFunction>();
        var unsigned = new List<PyFunction>();
        bool first = true, nested = false;
        PyModules.RegisterInstanceSourceLocated(n, "", "defs.py", 1, "/virtual/defs.py", false, ctx =>
        {
            object origin = PyTraceback.CreateModuleExecutionSourceWithCode(code, ctx);
            long frame = PyTraceback.PushFrameWithOrigin("defs.py", "<module>", origin);
            try
            {
                if (!first && !nested && values.Count == 1)
                {
                    // 相同代码、相同当前缓存模块、甚至相同进行中注册状态；但这是另一次手动运行。
                    nested = true;
                    PyModuleInstances.Execute(PyModules.Import(n));
                    nested = false;
                }
                PyFunction Make() => PyModuleInstances.CreateOwnedFunction(PyModuleInstances.CaptureDefinitionContext(ctx),
                    "method", sig, (_, fn, _, _, _) => fn, [], false, null);
                var value = Make();
                unsigned.Add(Make());
                values.Add(value);
                PyModuleInstances.StoreName(ctx, "method", value);
                PyOps.PublishLinkedFunction(value, "method");
                Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", value));
                if (first) { first = false; throw new PyValueError("retry"); }
            } finally { PyTraceback.PopTo(frame); }
        });
        Assert.Throws<PyValueError>(() => PyModules.Import(n));
        var current = PyModules.Import(n);
        Assert.Equal(3, values.Count);
        var proper = values[2];
        Assert.Same(values[0].Signature, proper.Signature);
        Assert.True(PyModules.IsCommittedPlainDefinition(n, "method", proper));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", values[0]));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", values[1]));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", unsigned[2]));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "other", proper));
        var detached = PyModuleInstances.Create(n);
        PyModuleInstances.Execute(detached);
        PyModuleInstances.Execute(current);
        Assert.Equal(5, values.Count);
        Assert.Same(values[4], current.GetAttr("method"));
        Assert.True(PyModules.IsCommittedPlainDefinition(n, "method", proper));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", values[3]));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", values[4]));
        current.SetAttr("method", values[0]);
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "method", values[0]));
        Assert.True(PyModules.IsCommittedPlainDefinition(n, "method", proper));
    }

    [Fact]
    public void AnUnprovedBuiltinsContextDoesNotInterruptARegularModuleDefinition()
    {
        string n = "unproved_instance_"+Guid.NewGuid().ToString("N");
        object code = PyTraceback.CreateCodeSource(n, "origin.py", null);
        var sig = PySignature.Create("entry", [], [], []);
        PyOps.FunctionDefinitionWithSource(sig, "entry", 1, code);
        PyModules.RegisterInstanceSourceLocated(n, "", "origin.py", 1, "/virtual/origin.py", false, ctx => {
            object owner = PyTraceback.CreateModuleExecutionSourceWithCode(code, ctx);
            long frame = PyTraceback.PushFrameWithOrigin("origin.py", "<module>", owner);
            try {
                PyModuleInstances.StoreName(ctx, "__builtins__", new PyDict());
                var fn = PyModuleInstances.CreateOwnedFunction(PyModuleInstances.CaptureDefinitionContext(ctx),
                    "entry", sig, (_, self, _, _, _) => self, [], false, null);
                PyModuleInstances.StoreName(ctx, "entry", fn);
                PyOps.PublishLinkedFunction(fn, "entry");
                PyModuleInstances.StoreName(ctx, "after", 37L);
            } finally { PyTraceback.PopTo(frame); }
        });
        var module = PyModules.Import(n);
        Assert.Equal(37L, module.GetAttr("after"));
        Assert.False(PyModules.IsCommittedPlainDefinition(n, "entry", Assert.IsType<PyFunction>(module.GetAttr("entry"))));
    }
}

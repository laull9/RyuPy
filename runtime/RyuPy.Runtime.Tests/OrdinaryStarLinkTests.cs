// 真实冷登记、预加载及重登记均走公开的 CIL 调用入口；拒绝不应运行替身源码正文。
using System;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class OrdinaryStarLinkTests
{
    private static void Register(string n, PyModuleExecute f) =>
        PyModules.RegisterInstanceSourceLocated(n, "", n + ".py", 1, "/virtual/" + n + ".py", false, f);
    [Fact]
    public void WrongContextWrongEdgeAndReplacementCannotStartCode()
    {
        string dst = "d" + Guid.NewGuid().ToString("N"), src = "s" + Guid.NewGuid().ToString("N");
        int calls = 0;
        Register(dst, ctx =>
        {
            Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ImportOrdinaryStar(new object(), dst, src));
            Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ImportOrdinaryStar(ctx, dst, dst));
            Register(src, _ => calls++);
            Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.ImportOrdinaryStar(ctx, dst, src));
        });
        Register(src, _ => calls++);
        PyModuleInstances.BindOrdinaryStar(dst, src);
        Assert.Throws<PyNotImplementedError>(() => PyModuleInstances.BindOrdinaryStar(dst, src));
        PyModules.Import(dst);
        Assert.False(PyModules.TryCached(src, out _));
        Assert.Equal(0, calls);
    }

    [Fact]
    public void CyclicUnfinishedSourceCannotPublishDuringWarmImport()
    {
        string dst = "p" + Guid.NewGuid().ToString("N"), src = "q" + Guid.NewGuid().ToString("N");
        int count = 0;
        Register(dst, ctx => PyModuleInstances.ImportOrdinaryStar(ctx, dst, src));
        Register(src, ctx =>
        {
            count++;
            PyModuleInstances.StoreName(ctx, "key", 4L);
            Assert.Throws<PyNotImplementedError>(() => PyModules.Import(dst));
            Assert.False(PyModules.TryCached(dst, out _));
        });
        PyModuleInstances.BindOrdinaryStar(dst, src);
        PyModules.Import(src);
        Assert.Equal(4L, PyModules.Import(dst).GetAttr("key"));
        Assert.Equal(1, count);
    }
}

// 冻结写收据只使用该次真实注册和已发布函数引用；未声明、旧宿主和失败代际保原合同。
using System;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyFrozenCallableExportsTests
{
    private static string Name() => "frozen_callable_test_" + Guid.NewGuid().ToString("N");
    private static PyFunction Function() => new("f", PySignature.Create("f", [], [], []),
        (_, _, _, _) => 1L, []);

    [Fact]
    public void ActualRegistrationKeepsSameReferenceAndRejectsHostOverlay()
    {
        var name = Name();
        object? slot = Function(); var original = slot; var replacement = Function(); int writes = 0;
        PyModules.RegisterFrozenCallableSourceLocated(name, "", "subject.py", 0, "", true, false,
            () => {}, key => key == "f" ? slot : throw new PyAttributeError("missing"),
            (module, key, value) =>
            {
                if (key != "f") { PyModules.SetDynamic(module, key, value); return; }
                PyModules.RequireFrozenCallableValue(slot, value);
                slot = value; writes++;
            }, "f", 0);
        var module = PyModules.Import(name);
        module.SetAttr("f", original); PyModules.SetDynamic(module, "f", original);
        Assert.Equal(2, writes); Assert.Same(original, slot);
        Assert.Throws<PyNotImplementedError>(() => module.SetAttr("f", replacement));
        Assert.Throws<PyNotImplementedError>(() => PyModules.SetDynamic(module, "f", replacement));
        Assert.Equal(2, writes); Assert.Same(original, module.GetAttr("f"));
        var marker = new object(); PyModules.SetDynamic(module, "new_field", marker);
        Assert.Same(marker, module.GetAttr("new_field"));
        // 后来的同名注册不能把旧缓存对象的收据替换为新权限。
        PyModules.Register(name, "", "new.py", () => {}, _ => replacement, PyModules.SetDynamic);
        Assert.Same(module, PyModules.Import(name));
        Assert.Throws<PyNotImplementedError>(() => PyModules.SetDynamic(module, "f", replacement));
        Assert.Same(original, module.GetAttr("f"));
    }

    [Fact]
    public void InvalidHostReceiptFailsClosedWithoutChangingOldHostSetter()
    {
        var denied = Name();
        PyModules.RegisterFrozenCallableSourceLocated(denied, "", "subject.py", 0, "", true, false,
            () => {}, _ => throw new PyAttributeError("missing"), PyModules.SetDynamic, "f", 0);
        var module = PyModules.Import(denied);
        Assert.Throws<PyNotImplementedError>(() => PyModules.SetDynamic(module, "f", new object()));
        Assert.Throws<PyAttributeError>(() => module.GetAttr("f"));
        var ordinary = Name();
        PyModules.Register(ordinary, "", "old.py", () => {}, _ => throw new PyAttributeError("missing"), PyModules.SetDynamic);
        var old = PyModules.Import(ordinary); var marker = new object();
        old.SetAttr("f", marker); PyModules.SetDynamic(old, "other", marker);
        Assert.Same(marker, old.GetAttr("f")); Assert.Same(marker, old.GetAttr("other"));
        Assert.Throws<PyNotImplementedError>(() => PyModules.RegisterFrozenCallableSourceLocated(Name(), "",
            "bad.py", 0, "", true, false, () => {}, _ => null, PyModules.SetDynamic, "f\0f", 0));
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    public void RetryFlagsKeepActualOldGenerationBoundary(int guard)
    {
        foreach (bool selected in new[] {false, true})
        {
            string name = Name(); int entries = 0; var error = new PyValueError("fail");
            PyModuleInit init = () => { entries++; if (guard == 1) _ = PyModules.Import(name); throw error; };
            PyModuleGet get = _ => throw new PyAttributeError(name);
            PyModuleSet set = PyModules.SetDynamic;
            if (selected)
                PyModules.RegisterFrozenCallableSourceLocated(name, "", "failed.py", 0, "", true, false,
                    init, get, set, "f", guard);
            else if (guard == 2)
                PyModules.RegisterCallableRetrySourceLocated(name, "", "failed.py", 0, "", true, false, init, get, set);
            else if (guard == 1)
                PyModules.RegisterRetryAwareSourceLocated(name, "", "failed.py", 0, "", true, false, init, get, set);
            else
                PyModules.RegisterSourceLocated(name, "", "failed.py", 0, "", true, false, init, get, set);
            Assert.Same(error, Assert.Throws<PyValueError>(() => PyModules.Import(name)));
            if (guard == 0)
            {
                Assert.Same(error, Assert.Throws<PyValueError>(() => PyModules.Import(name)));
                Assert.Equal(2, entries);
            }
            else
            {
                Assert.Throws<PyNotImplementedError>(() => PyModules.Import(name));
                Assert.Equal(1, entries);
            }
        }
    }
}

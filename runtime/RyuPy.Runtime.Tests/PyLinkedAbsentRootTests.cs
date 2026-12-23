using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedAbsentRootTests
{
    [Theory]
    [InlineData("present")]
    [InlineData("absent-name")]
    [InlineData("absent-attribute")]
    [InlineData("other-error")]
    public void LiveRootChecksTheActualGetterWithoutSwallowingUnrelatedErrors(string mode)
    {
        string stem = "active_root_" + Guid.NewGuid().ToString("N");
        string root = stem + "_root", arm = stem + "_arm";
        PyClass? captured = null;
        int reads = 0;
        PyModuleGet getter = key =>
        {
            if (key == "__name__") return root;
            if (key != "Origin") throw new PyAttributeError(key);
            reads++;
            return mode switch
            {
                "present" => captured,
                "absent-name" => throw new PyNameError("removed"),
                "absent-attribute" => throw new PyAttributeError("removed"),
                _ => throw new PyValueError("unrelated getter error")
            };
        };
        PyModuleGet local = key => key == "__name__" ? arm : throw new PyAttributeError(key);
        void Register(string module, PyModuleGet get, Action body)
        {
            var code = PyTraceback.CreateCodeSource(module, module + ".py", get);
            PyModules.Register(module, "", module + ".py", () =>
            {
                var owner = PyTraceback.CreateModuleExecutionSourceWithCode(code, null);
                long cookie = PyTraceback.PushFrameWithOrigin(module + ".py", "<module>", owner);
                try { body(); } finally { PyTraceback.PopTo(cookie); }
            }, get, (_, _, _) => throw new InvalidOperationException());
        }
        void Finish(string key, object?[] bases, string proof)
        {
            var cls = (PyClass)PyOps.PrepareSiblingClass(key, bases, "@linked:@live:" + proof);
            PyOps.FinalizeOrdinaryClass(cls);
            if (bases.Length == 0) captured = cls;
        }
        Register(arm, local, () => Finish("Arm", [captured], arm + "#Arm," + root + "#Origin"));
        Register(root, getter, () =>
        {
            Finish("Origin", [], root + "#Origin");
            Assert.NotNull(captured);
            if (mode == "present") PyModules.Import(arm);
            else if (mode == "other-error")
            {
                Assert.Contains("unrelated getter error", Assert.Throws<PyValueError>(() => PyModules.Import(arm)).Message);
            }
            else
            {
                Assert.Contains("exact committed classes", Assert.Throws<PyNotImplementedError>(() => PyModules.Import(arm)).Message);
            }
        });
        PyModules.Import(root);
        Assert.True(reads > 0);
    }
}

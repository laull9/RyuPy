// 同一正在初始化的源模块也必须核对具体类对象、原始父序列和当前运行，而非类名或静态图。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyLinkedDagTests
{
    [Fact]
    public void LocalOrderedMultipleRootsDuplicateErrorsAndDescendantAreRealClasses()
    {
        string module = "dag_native_" + Guid.NewGuid().ToString("N");
        var bindings = new Dictionary<string, PyClass>(StringComparer.Ordinal);
        object? Get(string key) => key == "__name__" ? module
            : bindings.TryGetValue(key, out var value) ? value : throw new PyAttributeError(key);
        PyModuleGet get = Get;
        var code = PyTraceback.CreateCodeSource(module, module + ".py", get);
        PyModules.Register(module, "", module + ".py", () =>
        {
            var owner = PyTraceback.CreateModuleExecutionSourceWithCode(code, null);
            long token = PyTraceback.PushFrameWithOrigin(module + ".py", "<module>", owner);
            try
            {
                PyClass Prepare(string key, object?[] frozen, params string[] parents) =>
                    (PyClass)PyOps.PrepareSiblingClass(key, frozen,
                        "@linked:@live:" + string.Join(",",new[] { key }.Concat(parents).Select(k => module + "#" + k)));
                PyClass Finish(PyClass cls)
                {
                    PyOps.FinalizeOrdinaryClass(cls);
                    bindings.Add(cls.Name,cls);
                    return cls;
                }
                var a = Finish(Prepare("A", []));
                var b = Finish(Prepare("B", []));
                var c = Finish(Prepare("C", []));
                var bad = Prepare("Duplicate", [a,a], "A","A");
                var duplicate = Assert.Throws<PyTypeError>(() => PyOps.FinalizeOrdinaryClass(bad));
                Assert.Contains("duplicate base class",duplicate.Message);
                Assert.Throws<PyNotImplementedError>(() => Prepare("Forged", [a,c], "A","B"));
                var x = Finish(Prepare("X", [b,c,a], "B","C","A"));
                var y = Finish(Prepare("Y", [x], "X"));
                Assert.Equal(new object?[] { b,c,a }, x.DirectBasesTuple().Items);
                Assert.Equal(new object?[] { x }, y.DirectBasesTuple().Items);
                var mro = new List<PyClass>();
                foreach(var inherited in y.MroClasses()) mro.Add(inherited);
                Assert.Equal(new PyClass[] { y,x,b,c,a }, mro);
                Assert.True(y.HasInstanceDictionary);
                Assert.False(y.HasSlotLayout);
            }
            finally { PyTraceback.PopTo(token); }
        }, get, (_, _, _) => throw new InvalidOperationException());
        PyModules.Import(module);
    }
}

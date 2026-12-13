// 真正的注册/导入/执行来源与原生工厂；这些是宿主 ABI 反证，不代替生成的 CIL。
using static RyuPy.Runtime.Tests.PyTypingNamedTupleDefinitionTests;
using F = RyuPy.Runtime.PyLexicalClassFactory;
using I = RyuPy.Runtime.PyModuleInstances;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyInstanceRecordTests
{
    private static string Register(Action<string, object> body)
    {
        string owner = "records_" + Guid.NewGuid().ToString("N");
        const string file = "records/__init__.py";
        var source = PyTraceback.CreateCodeSource(owner, file, null);
        PyModules.RegisterInstanceSourceLocated(owner, owner, file, 1, $"/virtual/{owner}/__init__.py", true, outer =>
        {
            object origin = PyTraceback.CreateModuleExecutionSourceWithCode(source, outer);
            long before = PyTraceback.PushFrameWithOrigin(file, "<module>", origin);
            try
            {
                PyModules.Import("typing");
                I.ClassGuard(outer);
                body(owner, outer);
            }
            finally { PyTraceback.PopTo(before); }
        });
        return owner;
    }

    private static PyDict Fields(object frame) => Assert.IsType<PyDict>(F.NamespaceGet(frame, "__annotations__"));

    [Fact]
    public void CapturedLookupAndOriginalFieldsPublishOnlyAfterFinish()
    {
        WithRoot(() =>
        {
            string key = Register((p, outer) =>
            {
                var captured = new PyDict();
                captured.Set("__name__", "captured");
                captured.Set("Number", PyType.Get("int"));
                I.StoreName(outer, "__builtins__", captured);
                I.DeleteName(outer, "__name__");
                I.StoreName(outer, "Row", 17L);
                object context = I.CaptureDefinitionContext(outer);
                I.StoreName(outer, "__builtins__", new PyDict());
                var frame = F.PrepareNamedTuple("Row", "Row", context, Root);
                var fields = Fields(frame);
                Assert.Empty(fields.Keys);
                Assert.Throws<PyNotImplementedError>(() => F.NamespaceSet(frame, "__annotations__", new PyDict()));
                fields.Set("z", I.LoadName(context, "Number"));
                I.StoreName(outer, "Number", PyType.Get("str"));
                Fields(frame).Set("a", I.LoadName(context, "Number"));
                Assert.Same(fields, Fields(frame));
                Assert.False(F.NamespaceContains(frame, "z"));
                Assert.Equal(17L, I.LoadName(outer, "Row"));
                PyClass cls = Assert.IsType<PyClass>(F.Finish(frame));
                Assert.Equal("captured", Get(cls, "__module__"));
                Assert.NotSame(fields, Annotations(cls));
                Assert.Same(Annotations(cls), Get(Get(cls, "__new__"), "__annotations__"));
                Assert.Equal(new[] { "z", "a" }, Annotations(cls).Keys.Cast<string>());
                Assert.Same(PyType.Get("int"), Annotations(cls).Get("z"));
                Assert.Same(PyType.Get("str"), Annotations(cls).Get("a"));
                Assert.Throws<PyNotImplementedError>(() => F.Finish(frame));
                Assert.Equal(17L, I.LoadName(outer, "Row"));
                I.StoreName(outer, "Row", cls);
            });
            var module = PyModules.Import(key);
            var row = Call(module.GetAttr("Row"), 8L, "a");
            Assert.Equal(8L, Get(row, "z"));
            Assert.Equal("a", Get(row, "a"));
            Assert.Throws<PyAttributeError>(() => module.GetAttr("__annotations__"));
        });
    }

    [Fact]
    public void ReflectionAndRebindingOnlyExposeValuesAndPreserveTheOldAbi()
    {
        WithRoot(() => PyModules.Import(Register((p, state) =>
        {
            object context = I.CaptureDefinitionContext(state);
            var view = Assert.IsType<PyDict>(I.CallDirectGlobals(state, I.LoadName(state, "globals")));
            Assert.Same(view, PyModules.Import(p).GetAttr("__dict__"));
            var fn = I.CreateOwnedFunction(context, "probe", PySignature.Create("probe", [], [], []),
                (_, _, _, _, _) => throw new Exception("must not call"), [], false, null);
            Assert.Same(view, Get(fn, "__globals__"));
            Assert.NotSame(context, Get(fn, "__builtins__"));
            I.StoreName(state, "__name__", view);
            I.StoreName(state, "globals", view);
            foreach (object? key in view.Keys)
                Assert.NotSame(context, view.Get(key));
            object? module = I.LoadName(state, "__name__");
            Assert.Same(view, module);
            object old = F.PrepareNamedTuple("Legacy", "outer.Legacy", module, Root);
            var replacement = new PyDict();
            F.NamespaceSet(old, "__annotations__", replacement);
            Assert.Same(replacement, Fields(old));
            Assert.Same(view, F.NamespaceGet(old, "__module__"));
            F.Abort(old);
            object record = F.PrepareNamedTuple("Row", "Row", context, Root);
            Assert.Same(view, F.NamespaceGet(record, "__module__"));
            Assert.Throws<PyNotImplementedError>(() => F.NamespaceSet(record, "__annotations__", replacement));
            F.Abort(record);
        })));
    }

    [Fact]
    public void RejectWrongRootsHookAndGenericInstanceEntry()
    {
        WithRoot(() => PyModules.Import(Register((p, state) =>
        {
            var context = I.CaptureDefinitionContext(state);
            Assert.Throws<PyNotImplementedError>(() => I.CreateClass(context, "Row", [Root]));
            var impostor = new PyFunction("NamedTuple", PySignature.Create("NamedTuple", [], [], []),
                (_, _, _, _) => throw new Exception("must not call"), []);
            Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "Row", context, impostor));
            Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "Row", context, new PyClass("NamedTuple")));
            Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "other.Row", context, Root));
            object? mro = Get(Root, "__mro_entries__");
            try
            {
                PyObject.SetAttr(Root, "__mro_entries__", impostor);
                Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "Row", context, Root));
            }
            finally { PyObject.SetAttr(Root, "__mro_entries__", mro); }
            Typing["NamedTuple"] = impostor;
            Assert.Throws<PyAssertionError>(() => F.PrepareNamedTuple("Row", "Row", context, Root));
        })));
    }

    [Fact]
    public void ForeignAndNestedActivationsCannotFinishOrUseCapturedContext()
    {
        WithRoot(() => PyModules.Import(Register((p, state) =>
        {
            object context = I.CaptureDefinitionContext(state);
            object frame = F.PrepareNamedTuple("Row", "Row", context, Root);
            Fields(frame).Set("x", PyType.Get("int"));
            PyModules.Import(Register((_, _) =>
            {
                Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "Row", context, Root));
                Assert.Throws<PyNotImplementedError>(() => F.Finish(frame));
                Assert.Throws<PyNotImplementedError>(() => Fields(frame));
            }));
            var decoy = PyTraceback.CreateCodeSource("foreign", "again", null);
            long bad = PyTraceback.PushFrameWithOrigin("again", "<module>", PyTraceback.CreateModuleExecutionSourceWithCode(decoy, state));
            try { Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "Row", context, Root)); }
            finally { PyTraceback.PopTo(bad); }
            var source = PyTraceback.CreateCodeSource(p, "again", null);
            var nested = PyTraceback.CreateModuleExecutionSourceWithCode(source, state);
            long depth = PyTraceback.PushFrameWithOrigin("again", "<module>", nested);
            try { Assert.Throws<PyNotImplementedError>(() => F.Finish(frame)); }
            finally { PyTraceback.PopTo(depth); }
            Assert.IsType<PyClass>(F.Finish(frame));
        })));
    }

    [Fact]
    public void FailureRetainsBindingAndRetryCannotRevivePriorContextOrShell()
    {
        WithRoot(() =>
        {
            object? previous = null, rejected = null, abandoned = null;
            string key = Register((p, outer) =>
            {
                object current = I.CaptureDefinitionContext(outer);
                if (previous is not null)
                {
                    Assert.Throws<PyNotImplementedError>(() => F.PrepareNamedTuple("Row", "Row", previous, Root));
                    Assert.Throws<PyNotImplementedError>(() => F.Finish(abandoned!));
                    object valid = F.PrepareNamedTuple("Row", "Row", current, Root);
                    Fields(valid).Set("data", PyType.Get("str"));
                    I.StoreName(outer, "Row", F.Finish(valid));
                    return;
                }
                previous = current;
                I.StoreName(outer, "Row", 7L);
                abandoned = F.PrepareNamedTuple("Row", "Row", current, Root);
                rejected = F.PrepareNamedTuple("Row", "Row", current, Root);
                Fields(rejected).Set("_bad", PyType.Get("str"));
                try { I.StoreName(outer, "Row", F.Finish(rejected)); }
                finally
                {
                    Assert.Throws<PyNotImplementedError>(() => F.Finish(rejected));
                    Assert.Equal(7L, I.LoadName(outer, "Row"));
                }
            });
            Assert.Throws<PyValueError>(() => PyModules.Import(key));
            Assert.False(PyModules.TryCached(key, out _));
            var row = PyModules.Import(key).GetAttr("Row");
            Assert.Equal("new", Get(Call(row, "new"), "data"));
            Assert.Equal(7L, I.LoadName(previous!, "Row"));
        });
    }
}

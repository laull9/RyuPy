// 词法单根只接原始 typing.NamedTuple；失败 frame 不得二次发布或变为普通词法基类。
using static RyuPy.Runtime.Tests.PyTypingNamedTupleDefinitionTests;
using F = RyuPy.Runtime.PyLexicalClassFactory;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyLexicalNamedTupleTests
{
    private static object Prepare(object? basis) =>
        F.PrepareNamedTuple("Pair", "factory.<locals>.Pair", "private_module", basis);

    [Fact]
    public void DedicatedFramePublishesOnlyFinishedTupleWithRealModuleAndAnnotations()
    {
        WithRoot(() =>
        {
            object frame = Prepare(Root);
            var fields = new PyDict();
            fields.Set("name", PyType.Get("str"));
            F.NamespaceSet(frame, "__annotations__", fields);
            var cls = Assert.IsType<PyClass>(F.Finish(frame));
            Assert.Equal("factory.<locals>.Pair", Get(cls, "__qualname__"));
            Assert.Equal("private_module", Get(cls, "__module__"));
            Assert.Same(PyType.Get("str"), Assert.IsType<PyDict>(Get(cls, "__annotations__")).Get("name"));
            Assert.Equal("value", Get(Call(cls, "value"), "name"));
            Assert.Throws<PyNotImplementedError>(() => F.Finish(frame));
            Assert.Throws<PyNotImplementedError>(() => F.NamespaceSet(frame, "other", 1L));
        });
    }

    [Fact]
    public void RejectsWrongBasesStaleRootsAndRetryAfterFailure()
    {
        WithRoot(() =>
        {
            foreach (object basis in new object[] { PyType.Get("object"), new PyClass("NamedTuple"), PyType.Get("tuple") })
                Assert.Throws<PyNotImplementedError>(() => Prepare(basis));
            object invalid = Prepare(Root);
            Assert.Throws<PyNotImplementedError>(() => F.NamespaceSet(invalid, "name", 4L));
            Assert.Throws<PyNotImplementedError>(() => F.NamespaceSet(invalid, "__annotations__", 4L));
            F.Abort(invalid);
            object? original = Get(Root, "__mro_entries__");
            try
            {
                PyObject.SetAttr(Root, "__mro_entries__", PyNone.Instance);
                Assert.Throws<PyNotImplementedError>(() => Prepare(Root));
            }
            finally { PyObject.SetAttr(Root, "__mro_entries__", original); }
            object frame = Prepare(Root);
            var fields = new PyDict();
            fields.Set("_hidden", PyType.Get("str"));
            F.NamespaceSet(frame, "__annotations__", fields);
            Assert.Throws<PyValueError>(() => F.Finish(frame));
            Assert.Throws<PyNotImplementedError>(() => F.Finish(frame));
            Typing["NamedTuple"] = PyNone.Instance;
            Assert.Throws<PyAssertionError>(() => Prepare(Root));
        });
    }
}

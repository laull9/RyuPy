// 精确 dict/普通视图：交付末项、首次真正耗尽、结构错误是三种不同状态。
using RyuPy.Runtime;

namespace RyuPy.Runtime.Tests;

public class PyDictExhaustionTests
{
    private static object Source(PyDict dict, int kind) =>
        kind < 0 ? dict : new PyDictView(dict, (PyDictViewKind)kind);

    [Theory]
    [InlineData(-1)]
    [InlineData((int)PyDictViewKind.Keys)]
    [InlineData((int)PyDictViewKind.Values)]
    [InlineData((int)PyDictViewKind.Items)]
    public void ExhaustionBelongsToTheCursorNotTheView(int kind)
    {
        var dict = new PyDict();
        object source = Source(dict, kind);
        object empty = PyOps.IterStart(source);
        Assert.False(PyOps.IterNextOk(empty));
        dict.Set("a", 1L);
        dict.Set("b", 2L);
        Assert.False(PyOps.IterNextOk(empty));
        object done = PyOps.IterStart(source);
        object last = PyOps.IterStart(source);
        Assert.True(PyOps.IterNextOk(done));
        Assert.True(PyOps.IterNextOk(last));
        dict.Set("b", 7L);
        Assert.True(PyOps.IterNextOk(done));
        Assert.True(PyOps.IterNextOk(last));
        var value = PyOps.IterValue(done);
        if (kind == (int)PyDictViewKind.Items)
            Assert.Equal(new object?[] { "b", 7L }, Assert.IsType<PyTuple>(value).Items);
        else if (kind == (int)PyDictViewKind.Values) Assert.Equal(7L, value);
        else Assert.Equal("b", value);
        Assert.False(PyOps.IterNextOk(done));

        dict.Delete("b");
        Assert.False(PyOps.IterNextOk(done));
        SizeError(last);
        dict.Set("c", 3L);
        Assert.False(PyOps.IterNextOk(done));
        SizeError(last);
        object fresh = PyOps.IterStart(source);
        Assert.True(PyOps.IterNextOk(fresh));
        Assert.True(PyOps.IterNextOk(fresh));
        Assert.False(PyOps.IterNextOk(fresh));
        dict.Clear();
        Assert.False(PyOps.IterNextOk(fresh));
    }

    private static void SizeError(object cursor) =>
        Assert.Equal("dictionary changed size during iteration",
            Assert.Throws<PyRuntimeError>(() => PyOps.IterNextOk(cursor)).PyMessage);

    [Fact]
    public void ModuleGlobalsKeepTheirIdentityAndForeignIterationStaysForeign()
    {
        object? context = null;
        string name = "iter_" + Guid.NewGuid().ToString("N");
        PyModules.RegisterInstanceSourceLocated(name, name, "mod.py", 1, "/virtual/mod.py", true, s => context = s);
        var module = PyModuleInstances.Create(name);
        PyModuleInstances.Execute(module);
        var dict = Assert.IsType<PyDict>(module.GetAttr("__dict__"));
        var direct = PyModuleInstances.CallDirectGlobals(context!, PyModuleInstances.LoadName(context!, "globals"));
        Assert.Same(dict, direct);
        object exhausted = PyOps.IterStart(direct);
        while (PyOps.IterNextOk(exhausted)) _ = PyOps.IterValue(exhausted);
        module.SetAttr("later", 42L);
        Assert.False(PyOps.IterNextOk(exhausted));
        Assert.Equal(42L, dict.Get("later"));
        Assert.Throws<NotSupportedException>(() => PyOps.IterStart(new PyForeignModuleStateTests.ForeignModule()));
    }

    private sealed class UserCursor : IPyIterator
    {
        private int count;
        public bool MoveNext() => ++count == 2;
        public object? Current() => "custom";
    }

    [Fact]
    public void ProtocolFallbackDoesNotAdoptTheDictionarySentinel()
    {
        var cursor = new UserCursor();
        var actual = PyOps.IterStart(cursor);
        Assert.Same(cursor, actual);
        Assert.False(PyOps.IterNextOk(actual));
        Assert.True(PyOps.IterNextOk(actual));
        Assert.Equal("custom", PyOps.IterValue(actual));
        Assert.False(PyOps.IterNextOk(actual));
    }
}

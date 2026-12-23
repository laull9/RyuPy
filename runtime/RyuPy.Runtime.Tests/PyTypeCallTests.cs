// 三参 type 的负域、真实父类、字典快照和守卫；绝不降级为首项类型查询。
using Xunit;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyTypeCallTests
{
    private static PyClass Create(object?[] bases, PyDict attrs)
    {
        var source = PyTraceback.CreateLegacyCodeSourceV1("original", "owner.py", _ => "live");
        long depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin("owner.py", "<module>", PyTraceback.CreateModuleExecutionSourceWithCode(source, null));
            return Assert.IsType<PyClass>(PyOps.CallValue(PyType.Get("type"), ["Result", new PyTuple(bases), attrs], [], []));
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }

    [Fact]
    public void RequiresRealOwnerUnlessModuleProvided()
    {
        var fields = new PyDict();
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(PyType.Get("type"), ["X", new PyTuple([]), fields], [], []));
        Assert.Equal("live", PyObject.GetAttr(Create([], fields), "__module__"));
        fields.Set("__module__", "explicit");
        var owner = PyOps.CallValue(PyType.Get("type"), ["X", new PyTuple([]), fields], [], []);
        Assert.Equal("explicit", PyObject.GetAttr(owner, "__module__"));
    }

    [Fact]
    public void IndependentClassAndNamespace()
    {
        var payload = new PyList();
        var attributes = new PyDict();
        attributes.Set("a", payload);
        var parent = Create([], attributes);
        var child = Create([parent], new PyDict());
        attributes.Set("a", 2L);
        Assert.Same(parent, child.BaseClass);
        Assert.Same(payload, PyObject.GetAttr(child, "a"));
        var instance = child.Invoke([], [], []);
        var dictionary = Assert.IsType<PyDict>(PyObject.GetAttr(instance, "__dict__"));
        dictionary.Set("a", 4L);
        Assert.Equal(4L, PyObject.GetAttr(instance, "a"));
        Assert.Same(payload, PyObject.GetAttr(parent, "a"));
        Assert.False(parent.Attributes.ContainsKey("__slots__"));
    }

    [Theory]
    [InlineData("__new__")]
    [InlineData("__init_subclass__")]
    [InlineData("__setattr__")]
    [InlineData("__classcell__")]
    [InlineData("__getattribute__")]
    [InlineData("__slots__")]
    public void RejectsUnsupportedNamespace(string key)
    {
        var fields = new PyDict();
        fields.Set(key, PyNone.Instance);
        Assert.Throws<PyNotImplementedError>(() => Create([], fields));
        Assert.Equal(1, fields.Count);
        var parent = Create([], new PyDict());
        if (key != "__slots__")
            Assert.Throws<PyNotImplementedError>(() => parent.SetAttr(key, PyNone.Instance));
    }

    [Fact]
    public void RejectsSpecialAndHookedParents()
    {
        var parent = new PyClass("Parent");
        PyOps.FinalizeOrdinaryClass(parent);
        Assert.Throws<PyNotImplementedError>(() => Create([parent, parent], new PyDict()));
        Assert.Throws<PyNotImplementedError>(() => Create([PyType.Get("list")], new PyDict()));
        parent.SetAttr("__init_subclass__", PyNone.Instance);
        Assert.Throws<PyNotImplementedError>(() => Create([parent], new PyDict()));
        var first = new PyClass("Root");
        PyOps.FinalizeOrdinaryClass(first);
        var replacement = PyOps.CallValue(PyDataclasses.CreateAttributes()["dataclass"], [first], ["slots"], [true]);
        Assert.Throws<PyNotImplementedError>(() => Create([replacement], new PyDict()));
    }

    [Fact]
    public void KeywordSnapshotRequiresActualTypeTarget()
    {
        var mapping = new PyDict();
        mapping.Set("x", 1L);
        var actual = PyType.Get("type");
        var seen = PyOps.BeginTypeKeywords(true, actual);
        Assert.Same(PyNone.Instance, PyOps.BeginTypeKeywords(false, actual));
        var unrelated = PyOps.BeginTypeKeywords(true, new PyClass("type"));
        Assert.Same(PyNone.Instance, unrelated);
        Assert.Same(mapping, PyOps.CaptureTypeKeyword(unrelated, "", mapping));
        var snapshot = Assert.IsType<PyDict>(PyOps.CaptureTypeKeyword(seen, "", mapping));
        mapping.Set("x", 2L);
        Assert.Equal(1L, snapshot.Get("x"));
        Assert.Throws<PyTypeError>(() => PyOps.CaptureTypeKeyword(seen, "x", 3L));
    }
}

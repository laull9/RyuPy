// NullHandler 独立载体、真实祖先与无输出合同的运行时单元测试。
using System;
using Xunit;
namespace RyuPy.Runtime.Tests;

public class PyLoggingNullHandlerTests
{
    private static object? Call(object obj, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(obj, name), args, [], []);

    // 未登记的宿主载体即便声明相同名字也不是原生 logging 类型。
    private sealed class HostDecoy(string name) : PyNativeObject
    {
        public override string TypeName => name;
        public override object? GetAttr(string attribute) => throw Missing(attribute);
    }

    [Fact]
    public void NativeHierarchyUsesActualSingletonTypesAndCarriers()
    {
        var first = PyLogging.CreateAttributes(); var second = PyLogging.CreateAttributes();
        foreach (string name in new[] { "Filterer", "Handler", "NullHandler", "StreamHandler", "_StderrHandler", "Logger", "RootLogger" })
            Assert.Same(first[name], second[name]);
        var silent = (PyNativeType)first["NullHandler"]!;
        var handler = (PyNativeType)first["Handler"]!;
        var filterer = (PyNativeType)first["Filterer"]!;
        var stream = (PyNativeType)first["StreamHandler"]!;
        var n = silent.Invoke([], [], []);
        var s = stream.Invoke([], [], []);
        Assert.Same(silent, PyObject.TypeOf(n));
        Assert.Same(silent, PyObject.GetAttr(n, "__class__"));
        Assert.Same(stream, PyObject.TypeOf(s));
        Assert.Same(first["_StderrHandler"], PyObject.TypeOf(first["lastResort"]));
        Assert.Same(first["RootLogger"], PyObject.TypeOf(first["root"]));
        Assert.Equal(new object?[] { silent, handler, filterer, PyBaseObject.Type },
            Assert.IsType<PyTuple>(silent.GetAttr("__mro__")).Items);
        Assert.True(handler.Accepts(n)); Assert.True(handler.Accepts(s));
        Assert.True(filterer.Accepts(first["root"]));
        Assert.False(stream.Accepts(n)); Assert.False(handler.Accepts(first["root"]));
        Assert.True(stream.IsSubclassOf(handler)); Assert.True(silent.IsSubclassOf(handler));
        Assert.False(silent.IsSubclassOf(stream)); Assert.False(stream.IsSubclassOf(silent));
        var decoy = (PyClass)PyOps.MakeClass("NullHandler", [], null);
        var impostor = decoy.Invoke([], [], []);
        Assert.False(silent.Accepts(impostor)); Assert.False(handler.Accepts(impostor));
        // 不改变旧真正流、logger 和其他原生类型的身份路由，全部使用 actual carrier。
        foreach (string name in new[] { "Filterer", "Handler", "NullHandler", "StreamHandler", "_StderrHandler", "Logger", "RootLogger" })
        {
            var fake = new HostDecoy(name);
            var actual = (PyNativeType)first[name]!;
            Assert.NotSame(actual, PyObject.TypeOf(fake));
            Assert.False(actual.Accepts(fake));
        }
        Assert.Throws<PyNotImplementedError>(() => handler.Invoke([], [], []));
        Assert.Throws<PyNotImplementedError>(() => filterer.Invoke([], [], []));
    }

    [Fact]
    public void NullCarrierOwnsLiveMetadataWithoutInvokingFiltersFormatOrLock()
    {
        var n = PyLoggingTypes.NullHandler.Invoke([], ["level"], ["INFO"])!;
        var other = PyLoggingTypes.NullHandler.Invoke([], [], [])!;
        Assert.Equal(20L, PyObject.GetAttr(n, "level"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(n, "name"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(n, "lock"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(n, "formatter"));
        var filters = Assert.IsType<PyList>(PyObject.GetAttr(n, "filters"));
        Assert.NotSame(filters, PyObject.GetAttr(other, "filters"));
        var cls = (PyClass)PyOps.MakeClass("Poison", [], null);
        cls.SetAttr("__str__", PyNativeFunctions.Create("str", ["self"], [null], 1,
            _ => throw new PyValueError("unexpected message formatting")));
        cls.SetAttr("filter", PyNativeFunctions.Create("filter", ["self", "record"], [null, null], 2,
            _ => throw new PyValueError("unexpected filter call")));
        var poison = cls.Invoke([], [], []);
        filters.Items.Add(poison);
        Assert.Same(filters, PyObject.GetAttr(n, "filters"));
        Call(n, "setFormatter", poison);
        Assert.Same(poison, PyObject.GetAttr(n, "formatter"));
        Call(n, "set_name", "quiet");
        Assert.Equal("quiet", PyObject.GetAttr(n, "name"));
        PyObject.SetAttr(n, "name", "quiet2");
        Assert.Equal("quiet2", Call(n, "get_name"));
        Call(n, "setLevel", "DEBUG");
        Assert.Equal(10L, PyObject.GetAttr(n, "level"));
        foreach (string method in new[] { "createLock", "acquire", "release", "flush", "close" })
            Assert.Same(PyNone.Instance, Call(n, method));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(n, "lock"));
        Assert.Equal(true, PyObject.GetAttr(n, "_closed"));
        Assert.Same(PyNone.Instance, Call(n, "handle", poison));
        Assert.Same(PyNone.Instance, Call(n, "emit", poison));
        Assert.Throws<PyTypeError>(() => Call(n, "handle"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(n, "filter"));
        Assert.Throws<PyNotImplementedError>(() => PyObject.SetAttr(n, "lock", poison));

        var logger = PyLogging.GetLogger("quiet." + Guid.NewGuid().ToString("N"));
        PyObject.SetAttr(logger, "propagate", false);
        Call(logger, "setLevel", "DEBUG");
        Assert.Same(PyNone.Instance, Call(logger, "addHandler", n));
        Call(logger, "addHandler", n);
        Assert.Single(Assert.IsType<PyList>(PyObject.GetAttr(logger, "handlers")).Items);
        Assert.Same(PyNone.Instance, Call(logger, "warning", poison));
        Assert.Throws<PyTypeError>(() => Call(logger, "addHandler", poison));
        Call(logger, "removeHandler", n);
        Assert.Empty(Assert.IsType<PyList>(PyObject.GetAttr(logger, "handlers")).Items);
    }
}

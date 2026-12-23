// 无目录基础类的直接真实对象、fallback副作用及冷拒绝预算。
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyNullTranslationsTests
{
    private static object? Call(object? self, string name, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(self, name), args, [], []);

    [Fact]
    public void OwnFieldsShareOnlyTheActualInstanceAndDoNotReadInput()
    {
        var type = PyNullTranslations.Build();
        object a = type.Invoke([], [], [])!, b = type.Invoke([new object()], [], [])!;
        Assert.Same(type, Assert.IsType<PyInstance>(a).Class);
        Assert.Same(type, Assert.IsType<PyInstance>(b).Class);
        Assert.Equal("gettext", PyObject.GetAttr(type, "__module__"));
        Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(type));
        var own = Assert.IsType<PyDict>(Call(a, "info"));
        Assert.Same(own, Call(a, "info"));
        Assert.NotSame(own, Call(b, "info"));
        var marker = new PyList();
        var plural = new PyList();
        own.Set("a", marker);
        Assert.Same(marker, own.Get("a"));
        Assert.Same(marker, Call(a, "gettext", marker));
        Assert.Same(marker, Call(a, "pgettext", plural, marker));
        Assert.Same(marker, Call(a, "ngettext", marker, plural, 1.0));
        Assert.Same(plural, Call(a, "npgettext", marker, marker, plural, 2L));
        Call(a, "__init__");
        Assert.NotSame(own, Call(a, "info"));
        Assert.Same(PyNone.Instance, Call(a, "charset"));
    }

    [Fact]
    public void TruthCallbackRebindsTheActualFallbackAndExceptionsKeepIdentity()
    {
        var type = PyNullTranslations.Build();
        object self = type.Invoke([], [], [])!, marker = new PyList([1L]);
        var goodType = new PyClass("NewFallback");
        int truth = 0, queries = 0;
        var good = new PyInstance(goodType);
        goodType.SetAttr("gettext", PyNativeFunctions.Create("gettext", ["self", "message"], [null, null], 2, args =>
        {
            Assert.Same(good, args[0]); Assert.Same(marker, args[1]);
            queries++;
            return marker;
        }));
        var redirectType = new PyClass("Redirect");
        var redirect = new PyInstance(redirectType);
        redirectType.SetAttr("__bool__", PyNativeFunctions.Create("__bool__", ["self"], [null], 1, _ =>
        {
            truth++;
            PyObject.SetAttr(self, "_fallback", good);
            return true;
        }));
        redirectType.SetAttr("gettext", PyNativeFunctions.Create("gettext", ["self", "message"], [null, null], 2,
            _ => throw new Xunit.Sdk.XunitException("stale fallback executed")));
        PyObject.SetAttr(self, "_fallback", redirect);
        Assert.Same(marker, Call(self, "gettext", marker));
        Assert.Equal(1, truth); Assert.Equal(1, queries);
        var bad = new PyClass("Bad");
        var boom = new PyValueError("bad fallback");
        bad.SetAttr("gettext", PyNativeFunctions.Create("gettext", ["self", "message"], [null, null], 2, _ => throw boom));
        PyObject.SetAttr(self, "_fallback", new PyInstance(bad));
        Assert.Same(boom, Assert.Throws<PyValueError>(() => Call(self, "gettext", marker)));
        Call(self, "__init__");
        Assert.Same(marker, Call(self, "gettext", marker));
    }

    [Fact]
    public void NativeFallbackCycleRefusesBeforeClrOverflowAndRecovers()
    {
        var type = PyNullTranslations.Build();
        object self = type.Invoke([], [], [])!;
        Call(self, "add_fallback", self);
        Assert.Throws<PyNotImplementedError>(() => Call(self, "gettext", "hello"));
        Assert.Throws<PyNotImplementedError>(() => Call(self, "add_fallback", self));
        Call(self, "__init__");
        Assert.Equal("hello", Call(self, "gettext", "hello"));
    }
}

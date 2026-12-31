// Canonical exact-str routes and explicit old authority boundaries; no enormous allocation.
using System.Numerics;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyTextLJustTests
{
    private static object? Root => PyObject.GetAttr(PyType.Get("str"), "ljust");
    private static object? Route(string route, object text, object?[] args, string[]? names = null)
    {
        names ??= [];
        object?[] values = System.Array.ConvertAll(names, _ => (object?)1L);
        return route switch
        {
            "direct" => PyOps.CallMethod(text, "ljust", args, names, values),
            "saved" => PyOps.CallValue(PyObject.GetAttr(text, "ljust"), args, names, values),
            "prepared" => PyOps.CallValue(PyOps.PrepareMethod(text, "ljust"), args, names, values),
            _ => PyOps.CallValue(Root, [text, .. args], names, values),
        };
    }

    private static readonly string[] Routes = ["direct", "saved", "prepared", "root"];

    [Fact]
    public void ExactTextRoutesUseCodepointsAndNoPadReference()
    {
        string source = new("a😀".AsSpan());
        string fill = new("x".AsSpan());
        string split = PyUnicodePoints.Concat("\ud83d", "\ude00");
        foreach (string route in Routes)
        {
            Assert.Same(source, Route(route, source, [2L]));
            Assert.Same(source, Route(route, source, [long.MinValue, fill]));
            Assert.Same(source, Route(route, source, [true, fill]));
            Assert.Equal("a😀  ", Route(route, source, [4L]));
            Assert.Equal("a😀😀😀", Route(route, source, [4L, "😀"]));
            Assert.Equal("a😀\0\0", Route(route, source, [4L, "\0"]));
            Assert.Equal("x", Route(route, "", [true, fill]));
            Assert.NotSame(fill, Route(route, "", [true, fill]));
            string joined = Assert.IsType<string>(Route(route, "\ud83d", [3L, "\ude00"]));
            Assert.True(PyUnicodePoints.IsSplit(joined, 0));
            Assert.Equal(3L, PyText.Length(joined));
            string preserved = Assert.IsType<string>(Route(route, split, [4L, fill]));
            Assert.True(PyUnicodePoints.IsSplit(preserved, 0));
            Assert.Equal(4L, PyText.Length(preserved));
            Assert.Same(split, Route(route, split, [2L]));
        }
    }

    [Fact]
    public void PositionalBindingAndWidthBeforeFill()
    {
        foreach (string route in Routes)
        {
            Assert.Equal("str.ljust() takes no keyword arguments",
                Assert.Throws<PyTypeError>(() => Route(route, "x", [], ["width"])).PyMessage);
            Assert.Equal("ljust expected at least 1 argument, got 0",
                Assert.Throws<PyTypeError>(() => Route(route, "x", [])).PyMessage);
            Assert.Equal("ljust expected at most 2 arguments, got 3",
                Assert.Throws<PyTypeError>(() => Route(route, "x", [1L, "", 0L])).PyMessage);
            Assert.Equal("'float' object cannot be interpreted as an integer",
                Assert.Throws<PyTypeError>(() => Route(route, "x", [1.0, ""])).PyMessage);
            foreach (BigInteger width in new[] { BigInteger.One << 63, -(BigInteger.One << 63) - 1 })
                Assert.Equal("Python int too large to convert to C ssize_t",
                    Assert.Throws<PyOverflowError>(() => Route(route, "x", [width, ""])).PyMessage);
            foreach (string fill in new[] { "", "xy", PyUnicodePoints.Concat("\ud83d", "\ude00") })
                Assert.Equal("The fill character must be exactly one character long",
                    Assert.Throws<PyTypeError>(() => Route(route, "x", [0L, fill])).PyMessage);
            Assert.Equal("The fill character must be a unicode character, not int",
                Assert.Throws<PyTypeError>(() => Route(route, "x", [0L, 1L])).PyMessage);
            Assert.Equal("x", Route(route, "x", [new BigInteger(long.MinValue)]));
        }
    }

    [Fact]
    public void CapacityMeasurementDoesNotAllocateHypotheticalResults()
    {
        int max = PyTextExpandTabs.MaxLength;
        Assert.Equal(max, PyTextLJust.Measure("", "x", max));
        Assert.Equal(max / 2, PyTextLJust.Measure("", "😀", max / 2));
        Assert.Throws<PyNotImplementedError>(() => PyTextLJust.Measure("", "😀", max / 2 + 1L));
        Assert.Throws<PyNotImplementedError>(() => PyTextLJust.Measure("", "x", long.MaxValue));
        Assert.Equal(0, PyTextLJust.Measure("x", "x", long.MinValue));
        string split = PyUnicodePoints.Concat("\ud83d", "\ude00");
        Assert.Equal(max / 2 - 2, PyTextLJust.Measure(split, "x", max / 2));
        Assert.Throws<PyNotImplementedError>(() => PyTextLJust.Measure(split, "x", max / 2 + 1L));
        Assert.Equal(max / 2 - 1, PyTextLJust.Measure("\ud83d", "\ude00", max / 2));
        Assert.Throws<PyNotImplementedError>(() => PyTextLJust.Measure("\ud83d", "\ude00", max / 2 + 1L));
    }

    [Fact]
    public void CanonicalRootAndSavedMetadataDoNotPublishInheritedMethod()
    {
        object? descriptor = Root;
        Assert.Same(descriptor, Root);
        Assert.Same(PyType.Get("str"), PyObject.GetAttr(descriptor, "__objclass__"));
        Assert.Equal("ljust", PyObject.GetAttr(descriptor, "__name__"));
        string exact = new("ab".AsSpan());
        object? bound = PyObject.GetAttr(exact, "ljust");
        Assert.Same(exact, PyObject.GetAttr(bound, "__self__"));
        Assert.Equal("ljust", PyObject.GetAttr(bound, "__name__"));

        var cls = (PyClass)PyOps.MakeClass("Text", [PyType.Get("str")], null);
        PyOps.FinalizeOrdinaryClass(cls);
        var sub = Assert.IsAssignableFrom<PyInstance>(cls.Invoke(["ab"], [], []));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(sub, "ljust"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(cls, "ljust"));
        Assert.Throws<PyNotImplementedError>(() => Route("root", sub, [4L]));
        Assert.Throws<PyNotImplementedError>(() => Route("direct", exact, [4L, sub]));
        Assert.False(PyStringMethods.Has("ljust"));
        Assert.False(PyStringDescriptors.IsMethod("ljust"));
        Assert.True(PyStringDescriptors.IsCanonicalMethod("ljust"));
        Assert.Throws<PyTypeError>(() => Route("root", new PyInstance(new PyClass("str")), [4L]));
        foreach (string name in new[] { "rjust", "center" })
        {
            Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(exact, name));
            Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(PyType.Get("str"), name));
        }
    }

    [Fact]
    public void ExcludedIndexAndFillNeverCallUserCode()
    {
        int invoked = 0;
        var cls = new PyClass("Index");
        var callback = PyNativeFunctions.CreateVariadic("index_or_str", _ => { invoked++; return 5L; });
        cls.SetAttr("__index__", callback);
        cls.SetAttr("__str__", callback);
        cls.SetAttr("__len__", callback);
        var value = new PyInstance(cls);
        foreach (string route in Routes)
        {
            Assert.Throws<PyTypeError>(() => Route(route, "abc", [value, "x"]));
            Assert.Throws<PyTypeError>(() => Route(route, "abc", [0L, value]));
        }
        Assert.Equal(0, invoked);
    }
}

using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyDateTimeFormatTests
{
    private static object New(string type, object?[] args, string[]? names = null, object?[]? values = null) =>
        PyOps.CallValue(PyDateTimeModule.CreateAttributes()[type], args, names ?? [], values ?? [])!;
    private static object? Format(object value, object? format) =>
        PyOps.CallValue(PyObject.GetAttr(value, "strftime"), [format], [], []);

    [Fact]
    public void FormatsSealedDateAndFixedZonedDateTime()
    {
        const string pattern = "%Y|%y|%m|%d|%H|%I|%M|%S|%f|%j|%w|%u|%%|%z|%Z";
        Assert.Equal("1|01|01|01|00|12|00|00|000000|001|1|1|%||", Format(New("date", [1L, 1L, 1L]), pattern));
        Assert.Equal("2024|24|03|03|00|12|00|00|000000|063|0|7|%||", Format(New("date", [2024L, 3L, 3L]), pattern));
        object delta = New("timedelta", [], ["hours", "minutes", "seconds", "microseconds"], [-2L, -3L, -4L, -5L]);
        object zone = New("timezone", [delta, "%Y%z中"]);
        object value = New("datetime", [2024L, 2L, 29L, 13L, 14L, 15L, 16L, zone], ["fold"], [1L]);
        Assert.Equal("2024|24|02|29|13|01|14|15|000016|060|4|4|%|-020304.000005|%Y%z中", Format(value, pattern));
        Assert.Equal("年🐍\n%:2024:%z", Format(value, "年🐍\n%%:%Y:%%z"));
        Assert.Equal("", Format(value, ""));
        Assert.Equal("2024-02-29", PyOps.CallValue(PyObject.GetAttr(value, "strftime"), [], ["format"], ["%Y-%m-%d"]));
        Assert.Same(zone, PyObject.GetAttr(value, "tzinfo"));
        Assert.Equal(1L, PyObject.GetAttr(value, "fold"));
        object far = New("datetime", [2024L, 1L, 1L], ["tzinfo"], [New("timezone", [New("timedelta", [], ["hours"], [20L])])]);
        Assert.Equal("+2000|UTC+20:00", Format(far, "%z|%Z"));
    }

    [Fact]
    public void RejectsUnsupportedFormatsAndCustomZonesWithoutInvokingTheirHooks()
    {
        object date = New("date", [2024L, 2L, 29L]);
        foreach (string text in new[] { "%Q", "%", "%4Y", "%-d", "%a", "%G", "%:z" })
            Assert.Throws<PyNotImplementedError>(() => Format(date, text));
        foreach (string text in new[] { "x\0%Y", "\ud800", "\udc00" })
            Assert.Throws<PyNotImplementedError>(() => Format(date, text));
        Assert.Throws<PyTypeError>(() => Format(date, PyNone.Instance));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(PyObject.GetAttr(date, "strftime"), [], [], []));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(New("time", []), "strftime"));

        int calls = 0;
        var cls = (PyClass)PyOps.PrepareRuntimeDerivedClassForMode("FormatZone", [PyDateTimeTzInfo.Root], false);
        foreach (string name in new[] { "utcoffset", "dst", "tzname" })
            cls.SetAttr(name, PyNativeFunctions.Create(name, ["self", "dt"], [null, null], 2,
                _ => { calls++; return name == "tzname" ? "zone" : new PyDateTimeDelta(0L); }));
        PyOps.FinalizeOrdinaryClass(cls);
        object? zone = cls.Invoke([], [], []);
        object value = New("datetime", [2024L, 2L, 29L], ["tzinfo"], [zone]);
        foreach (string fmt in new[] { "%Y", "%z", "%Z", "" })
            Assert.Throws<PyNotImplementedError>(() => Format(value, fmt));
        Assert.Equal(0, calls);
    }
}

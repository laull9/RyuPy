// 日期专测不用宿主本地时区；所有边界以公历和微秒整数表达。
using System;
using Xunit;
namespace RyuPy.Runtime.Tests;
public class PyDateTimeTests
{
    private static object New(string type, object?[] args, string[]? names = null, object?[]? values = null) =>
        PyOps.CallValue(PyDateTimeModule.CreateAttributes()[type], args, names ?? [], values ?? [])!;
    private static object? Call(object value, string method, params object?[] args) => PyOps.CallValue(PyObject.GetAttr(value, method), args, [], []);
    [Fact]
    public void NegativeDeltaNormalizesAndFractionalConstructionRoundsOnce()
    {
        object delta = New("timedelta", [], ["microseconds"], [-1L]);
        Assert.Equal(-1L, PyObject.GetAttr(delta, "days")); Assert.Equal(86399L, PyObject.GetAttr(delta, "seconds"));
        Assert.Equal(999999L, PyObject.GetAttr(delta, "microseconds")); Assert.Equal("-1 day, 23:59:59.999999", PyRepr.Str(delta));
        Assert.Equal(0L, PyObject.GetAttr(New("timedelta", [], ["microseconds"], [0.5]), "microseconds"));
        Assert.Equal(0L, PyObject.GetAttr(New("timedelta", [], ["milliseconds"], [0.0005]), "microseconds"));
        Assert.Equal(2L, PyObject.GetAttr(New("timedelta", [], ["microseconds"], [1.5]), "microseconds"));
        Assert.Throws<PyOverflowError>(() => New("timedelta", [], ["days"], [1000000000L]));
        object large = New("timedelta", [], ["days", "microseconds"], [999999999L, 1L]);
        Assert.Equal(86399999913600.0, Call(large, "total_seconds"));
    }
    [Fact]
    public void FixedOffsetsBeyondClrLimitAndUtcEqualityAreExact()
    {
        object offset = New("timedelta", [], ["hours"], [20L]); object zone = New("timezone", [offset]);
        Assert.Equal("UTC+20:00", PyRepr.Str(zone));
        object utc = PyObject.GetAttr(PyDateTimeModule.CreateAttributes()["timezone"], "utc")!;
        object first = New("datetime", [2024L, 1L, 2L, 20L], ["tzinfo"], [zone]);
        object second = New("datetime", [2024L, 1L, 2L], ["tzinfo"], [utc]);
        Assert.True(PyHash.Equal(first, second)); Assert.Equal(PyHash.Of(first), PyHash.Of(second));
        Assert.Throws<PyValueError>(() => New("timezone", [New("timedelta", [], ["hours"], [24L])]));
        object naive = New("datetime", [2024L, 1L, 2L]); Assert.False(PyHash.Equal(naive, second));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(naive, "tzinfo"));
        Assert.Same(PyNone.Instance, PyObject.GetAttr(New("time", []), "tzinfo"));
        Assert.Throws<PyTypeError>(() => Call(naive, "__lt__", second));
    }
    [Fact]
    public void LeapDayMicrosecondRolloverAndDateDaysOnlyAreCorrect()
    {
        object value = New("datetime", [2024L, 2L, 28L, 23L, 59L, 59L, 999999L]);
        object one = New("timedelta", [], ["microseconds"], [1L]);
        Assert.Equal("2024-02-29 00:00:00", PyRepr.Str(Call(value, "__add__", one)));
        object day = New("date", [2024L, 2L, 28L]);
        Assert.Equal("2024-02-28", PyRepr.Str(Call(day, "__add__", one)));
        Assert.Throws<PyValueError>(() => New("date", [2023L, 2L, 29L]));
        Assert.Throws<PyOverflowError>(() => Call(New("date", [1L, 1L, 1L]), "__sub__", New("timedelta", [1L])));
        Assert.Equal("01:02:03.000456", Call(New("time", [1L, 2L, 3L, 456L]), "isoformat"));
    }
    [Fact]
    public void CombineKeepsCanonicalTypeDateAndClockFieldsWithOmittedZoneDistinctFromNone()
    {
        var attributes = PyDateTimeModule.CreateAttributes();
        object type = attributes["datetime"]!;
        Assert.Same(type, PyDateTimeModule.CreateAttributes()["datetime"]);
        var combine = Assert.IsType<PyFunction>(PyObject.GetAttr(type, "combine"));
        Assert.Same(combine, PyObject.GetAttr(type, "combine"));
        Assert.Equal("combine", combine.Name);
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(attributes["date"], "combine"));
        object date = New("datetime", [2024L, 2L, 29L, 17L, 4L, 5L]);
        object zone = New("timezone", [New("timedelta", [0L, 20700L])]);
        object time = New("time", [1L, 2L, 3L, 456789L, zone], ["fold"], [1L]);
        var result = Assert.IsType<PyDateTimeValue>(PyOps.CallValue(combine, [date, time], [], []));
        Assert.Same(type, PyObject.TypeOf(result));
        Assert.Equal("2024-02-29T01:02:03.456789+05:45", Call(result, "isoformat"));
        Assert.Equal(1L, PyObject.GetAttr(result, "fold"));
        Assert.Same(zone, PyObject.GetAttr(result, "tzinfo"));
        var cleared = PyOps.CallValue(combine, [], ["time", "date", "tzinfo"], [time, date, PyNone.Instance]);
        Assert.Same(PyNone.Instance, PyObject.GetAttr(cleared, "tzinfo"));
        Assert.Equal("2024-02-29T01:02:03.456789", Call(cleared!, "isoformat"));
        var overridden = PyOps.CallValue(combine, [date, time, PyDateTimeModule.Utc], [], []);
        Assert.Same(PyDateTimeModule.Utc, PyObject.GetAttr(overridden, "tzinfo"));
        Assert.Equal("2024-02-29T01:02:03.456789+00:00", Call(overridden!, "isoformat"));
        var largest = PyOps.CallValue(combine, [PyObject.GetAttr(attributes["date"], "max"),
            PyObject.GetAttr(attributes["time"], "max")], [], []);
        Assert.Equal("9999-12-31T23:59:59.999999", Call(largest!, "isoformat"));
    }

    [Fact]
    public void CombineDoesNotInvokeLocalTimezoneUntilActualConsumption()
    {
        object? seen = null;
        int calls = 0;
        var cls = (PyClass)PyOps.PrepareRuntimeDerivedClassForMode("CombineZone", [PyDateTimeTzInfo.Root], false);
        cls.SetAttr("utcoffset", PyNativeFunctions.Create("utcoffset", ["self", "dt"], [null, null], 2,
            args => { calls++; seen = args[1]; return new PyDateTimeDelta(7200000000L); }));
        PyOps.FinalizeOrdinaryClass(cls);
        object? zone = cls.Invoke([], [], []);
        object clock = New("time", [2L], ["tzinfo", "fold"], [zone, 1L]);
        object date = New("date", [2024L, 10L, 27L]);
        var combine = PyObject.GetAttr(PyDateTimeModule.CreateAttributes()["datetime"], "combine");
        var result = PyOps.CallValue(combine, [date, clock], [], []);
        Assert.Equal(0, calls);
        Assert.Same(zone, PyObject.GetAttr(result, "tzinfo"));
        Assert.Equal(1L, PyObject.GetAttr(result, "fold"));
        Assert.Equal("2024-10-27T02:00:00+02:00", Call(result!, "isoformat"));
        Assert.Same(result, seen);
        Assert.Equal(1, calls);
        var explicitZone = PyOps.CallValue(combine, [date, New("time", []), zone], [], []);
        Assert.Same(zone, PyObject.GetAttr(explicitZone, "tzinfo"));
        Assert.Equal(1, calls);
    }

    [Fact]
    public void CombineRejectsNonNativeArgumentsAndUsesExistingBinder()
    {
        object? combine = PyObject.GetAttr(PyDateTimeModule.CreateAttributes()["datetime"], "combine");
        object date = New("date", [2024L, 1L, 2L]);
        object time = New("time", [1L]);
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, ["2024-01-02", time], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, [date, date], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, [date, time, new object()], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, [date], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, [date, time], ["unknown"], [1L]));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, [date, time], ["date"], [date]));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(combine, [date, time, null, null], [], []));
    }
}

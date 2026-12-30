using System;
using Xunit;

namespace RyuPy.Runtime.Tests;

public sealed class PyDateTimeNowFixedTests
{
    [Fact]
    public void RealFixedOffsetsKeepIdentityAndUseUtcClockBracket()
    {
        object datetime = PyDateTimeModule.CreateAttributes()["datetime"]!;
        object? f = PyObject.GetAttr(datetime, "now");
        foreach (var zone in new[] {
            PyDateTimeModule.Utc,
            new PyDateTimeZone(72000000000L, "wide"),
            new PyDateTimeZone(10807123456L, null),
            new PyDateTimeZone(-32405654321L, null) })
        {
            long before = DateTime.UtcNow.Ticks / 10;
            var result = Assert.IsType<PyDateTimeValue>(PyOps.CallValue(f, [zone], [], []));
            long after = DateTime.UtcNow.Ticks / 10;
            Assert.InRange(result.Microseconds - zone.Offset, before, after);
            Assert.Same(zone, result.Zone);
            Assert.True(result.IsDateTime);
            Assert.Equal(0L, result.GetAttr("fold"));
        }
    }

    [Fact]
    public void NoLocalOrOtherTimezoneAndOrdinaryArgumentErrors()
    {
        object? f = PyObject.GetAttr(PyDateTimeModule.CreateAttributes()["datetime"], "now");
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(f, [], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(f, [PyNone.Instance], [], []));
        Assert.Throws<PyNotImplementedError>(() => PyOps.CallValue(f, [new object()], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(f, [PyDateTimeModule.Utc, PyNone.Instance], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(f, [], ["unknown"], [PyDateTimeModule.Utc]));
    }
}

// 日期模块以公历 ordinal 和整数微秒为语义核心，不使用受 ±14 小时约束的 DateTimeOffset。
using System;
using System.Collections.Generic;
using System.Numerics;
namespace RyuPy.Runtime;
/// <summary>日期、时间、时间差和固定偏移时区的有限标准库入口。</summary>
public static class PyDateTimeModule
{
    internal const long Day = 86400000000L;
    internal static readonly PyDateTimeZone Utc = new(0, null);
    private static readonly object MissingCombineZone = new();
    /// <summary>创建原生类型以及明确实现的类方法和常量。</summary>
    public static Dictionary<string, object?> CreateAttributes() => new(Canonical.Value, StringComparer.Ordinal);
    private static readonly Lazy<Dictionary<string, object?>> Canonical = new(BuildAttributes);
    private static Dictionary<string, object?> BuildAttributes()
    {
        var date = Type("date", ["year", "month", "day"], [null, null, null], 3, a => PyDateTimeValue.Create(a, false), v => v is PyDateTimeValue);
        var datetime = Type("datetime", ["year", "month", "day", "hour", "minute", "second", "microsecond", "tzinfo", "fold"],
            [null, null, null, 0L, 0L, 0L, 0L, null, 0L], 3, a => PyDateTimeValue.Create(a, true), v => v is PyDateTimeValue { IsDateTime: true }, ["date"],
            ["pos", "pos", "pos", "pos", "pos", "pos", "pos", "pos", "kwonly"]);
        var time = Type("time", ["hour", "minute", "second", "microsecond", "tzinfo", "fold"], [0L, 0L, 0L, 0L, null, 0L], 0,
            a => PyDateTimeClock.Create(a), v => v is PyDateTimeClock, [], ["pos", "pos", "pos", "pos", "pos", "kwonly"]);
        var delta = Type("timedelta", ["days", "seconds", "microseconds", "milliseconds", "minutes", "hours", "weeks"],
            [0L, 0L, 0L, 0L, 0L, 0L, 0L], 0, PyDateTimeDelta.Create, v => v is PyDateTimeDelta);
        var zone = Type("timezone", ["offset", "name"], [null, PyDateTimeZone.MissingName], 1, a => PyDateTimeZone.Create(a), v => v is PyDateTimeZone);
        var tzinfo = PyDateTimeTzInfo.Root;
        zone.ConfigureIdentityBase(tzinfo);
        zone.SetAttr("utc", Utc);
        zone.SetAttr("min", new PyDateTimeZone(-Day + 60000000L, null)); zone.SetAttr("max", new PyDateTimeZone(Day - 60000000L, null));
        date.SetAttr("fromordinal", Function("fromordinal", ["n"], [null], 1, a => PyDateTimeValue.FromOrdinal(Index(a[0]), false)));
        datetime.SetAttr("fromordinal", Function("fromordinal", ["n"], [null], 1, a => PyDateTimeValue.FromOrdinal(Index(a[0]), true)));
        datetime.SetAttr("combine", Function("combine", ["date", "time", "tzinfo"], [null, null, MissingCombineZone], 2, Combine));
        datetime.SetAttr("now", Function("now", ["tz"], [PyNone.Instance], 0, a => Now(a[0])));
        date.SetAttr("min", new PyDateTimeValue(0, false, null, 0)); date.SetAttr("max", new PyDateTimeValue(new DateTime(9999, 12, 31).Ticks / 10, false, null, 0));
        datetime.SetAttr("min", new PyDateTimeValue(0, true, null, 0)); datetime.SetAttr("max", new PyDateTimeValue(DateTime.MaxValue.Ticks / 10, true, null, 0));
        date.SetAttr("resolution", new PyDateTimeDelta(Day)); datetime.SetAttr("resolution", new PyDateTimeDelta(1));
        time.SetAttr("min", new PyDateTimeClock(0, null, 0)); time.SetAttr("max", new PyDateTimeClock(Day - 1, null, 0)); time.SetAttr("resolution", new PyDateTimeDelta(1));
        delta.SetAttr("min", new PyDateTimeDelta(-new BigInteger(999999999) * Day));
        delta.SetAttr("max", new PyDateTimeDelta(new BigInteger(1000000000) * Day - 1)); delta.SetAttr("resolution", new PyDateTimeDelta(1));
        return new() { ["date"] = date, ["datetime"] = datetime, ["time"] = time, ["timedelta"] = delta, ["timezone"] = zone, ["tzinfo"] = tzinfo, ["MINYEAR"] = 1L, ["MAXYEAR"] = 9999L };
    }
    private static object Now(object? value)
    {
        // 仅真实固定时区，先拒绝本地/外部/自定义时区，再读取实际UTC时钟；不执行任何偏移回调。
        if (value is not PyDateTimeZone zone)
            throw new PyNotImplementedError("datetime.now requires an explicit native fixed timezone");
        long civil = DateTime.UtcNow.Ticks / 10 + zone.Offset;
        if (civil < 0 || civil > DateTime.MaxValue.Ticks / 10) throw new PyOverflowError("date value out of range");
        return new PyDateTimeValue(civil, true, zone, 0);
    }
    private static object Combine(object?[] args)
    {
        if (args[0] is not PyDateTimeValue date)
            throw new PyTypeError("combine() argument 1 must be datetime.date");
        if (args[1] is not PyDateTimeClock time)
            throw new PyTypeError("combine() argument 2 must be datetime.time");
        // 省略时区保留time中的真实引用；显式None清除。仅接受本地时区，不调用外来类桥或偏移回调。
        object? zone = ReferenceEquals(args[2], MissingCombineZone) ? time.Zone : args[2];
        if (zone is IPyForeignObject || zone is PyInstance instance &&
            (instance.ForeignInstance is not null || instance.Class.HasForeignHierarchy || instance.Class.ForeignClass is not null))
            throw new PyTypeError("tzinfo argument must be None or of a local tzinfo subclass");
        return new PyDateTimeValue(date.Microseconds / Day * Day + time.Microseconds, true, Zone(zone), time.Fold);
    }
    private static PyNativeType Type(string name, string[] names, object?[] defaults, int required, Func<object?[], object?> body,
        Func<object?, bool> accepts, string[]? bases = null, string[]? kinds = null)
    {
        var function = PyNativeFunctions.Create(name, names, defaults, required, body, kinds);
        return new(name, "datetime", (a, k, v) => PyOps.CallValue(function, a, k, v), accepts, bases ?? []);
    }
    internal static PyFunction Function(string name, string[] names, object?[] defaults, int required, Func<object?[], object?> body) =>
        PyNativeFunctions.Create(name, names, defaults, required, body);
    internal static PyFunction Zero(string name, Func<object?> body) => Function(name, [], [], 0, _ => body());
    internal static PyFunction One(string name, Func<object?, object?> body) => Function(name, ["other"], [null], 1, a => body(a[0]));
    internal static BigInteger Integer(object? value) => value switch
    { long n => n, int n => n, bool b => b ? 1 : 0, BigInteger n => n, _ => throw new PyTypeError("integer argument expected") };
    internal static int Index(object? value)
    {
        if (value is not (long or int or bool or BigInteger))
        {
            if (!PyObject.TryMethod(value, "__index__", [], out value)) throw new PyTypeError("integer argument expected");
        }
        BigInteger n = Integer(value);
        if (n < int.MinValue || n > int.MaxValue) throw new PyOverflowError("Python int too large to convert to C long");
        return (int)n;
    }
    internal static BigInteger Floor(BigInteger n, BigInteger d)
    { BigInteger q = BigInteger.DivRem(n, d, out var r); return r.Sign < 0 ? q - 1 : q; }
    internal static BigInteger Round(BigInteger n, BigInteger d)
    {
        if (d.Sign < 0) { n = -n; d = -d; }
        BigInteger q = Floor(n, d), r = n - q * d;
        return r * 2 > d || r * 2 == d && !q.IsEven ? q + 1 : q;
    }
    internal static (BigInteger Numerator, BigInteger Denominator) Ratio(object? value)
    {
        if (value is not double number) return (Integer(value), BigInteger.One);
        if (double.IsNaN(number)) throw new PyValueError("cannot convert float NaN to integer");
        if (double.IsInfinity(number)) throw new PyOverflowError("cannot convert float infinity to integer");
        long bits = BitConverter.DoubleToInt64Bits(number); int exponent = (int)((bits >> 52) & 2047);
        BigInteger mantissa = bits & 0xfffffffffffffL;
        if (exponent != 0) mantissa += BigInteger.One << 52;
        int shift = exponent == 0 ? -1074 : exponent - 1075;
        if (bits < 0) mantissa = -mantissa;
        return shift >= 0 ? (mantissa << shift, BigInteger.One) : (mantissa, BigInteger.One << -shift);
    }
    // 先确定二进制指数、舍入有效位，再缩放；不能分别把大分子/分母转 double 导致双舍入。
    internal static double FractionDouble(BigInteger numerator, BigInteger denominator)
    {
        if (denominator.IsZero) throw new PyZeroDivisionError("division by zero");
        bool negative = numerator.Sign < 0 ^ denominator.Sign < 0;
        BigInteger n = BigInteger.Abs(numerator), d = BigInteger.Abs(denominator);
        if (n.IsZero) return negative ? -0.0 : 0.0;
        int exponent = checked((int)(n.GetBitLength() - d.GetBitLength()));
        if (exponent >= 0 ? n < (d << exponent) : (n << -exponent) < d) exponent--;
        int shift = exponent < -1022 ? 1074 : 52 - exponent;
        BigInteger rounded = shift >= 0 ? Round(n << shift, d) : Round(n, d << -shift);
        double result = Math.ScaleB((double)rounded, -shift);
        return negative ? -result : result;
    }
    internal static object Number(BigInteger value) => value >= long.MinValue && value <= long.MaxValue ? (object)(long)value : value;
    internal static object Compare(string op, int? compare) => compare is null ? PyNotImplemented.Instance : op switch
    { "__eq__" => compare == 0, "__ne__" => compare != 0, "__lt__" => compare < 0, "__le__" => compare <= 0, "__gt__" => compare > 0, _ => compare >= 0 };
    internal static bool Comparison(string name) => name is "__eq__" or "__ne__" or "__lt__" or "__le__" or "__gt__" or "__ge__";
    internal static object? Zone(object? value) => PyDateTimeZoneProtocol.Check(value);
}

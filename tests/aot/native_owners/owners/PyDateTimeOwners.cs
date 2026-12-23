// 日期声明者和访问者分离：显式借用 date.isoformat 不可按接收者同名方法重新分派。
#if NATIVE_TYPE_OWNERS
using System;
namespace RyuPy.Runtime;

public sealed partial class PyDateTimeValue
{
    internal static void InstallOwners(PyNativeType date, PyNativeType datetime)
    {
        static PyOwnerMethod Unary(PyNativeType owner, string name, Func<PyDateTimeValue, object> apply) =>
            new(owner, name, (receiver, args, names, _) =>
            {
                if (names.Length != 0 || args.Length != 0)
                    throw new PyTypeError($"{name}() takes no arguments");
                return apply((PyDateTimeValue)receiver);
            });

        date.SealPhysical(null,
            new PyOwnerField(date, "year", static x => (long)((PyDateTimeValue)x).Calendar.Year),
            Unary(date, "weekday", static x => (long)(((int)x.Calendar.DayOfWeek + 6) % 7)),
            Unary(date, "toordinal", static x => x.Microseconds / PyDateTimeModule.Day + 1),
            Unary(date, "isoformat", static x => x.DateString()),
            new PyOwnerFactory(date, "fromordinal", (access, args, names, _) =>
            {
                if (names.Length != 0) throw new PyTypeError("fromordinal() takes no keyword arguments");
                if (args.Length != 1) throw new PyTypeError($"fromordinal() takes exactly one argument ({args.Length} given)");
                bool full = ReferenceEquals(access, datetime);
                if (!full && !ReferenceEquals(access, date))
                    throw new PyNotImplementedError("unsupported date constructor");
                return FromOrdinal(PyDateTimeModule.Index(args[0]), full);
            }));
        var signature = PySignature.Create("isoformat", ["sep", "timespec"], ["pos", "pos"], ["1", "1"]);
        datetime.SealPhysical(date,
            new PyOwnerField(datetime, "hour", static x => (long)((PyDateTimeValue)x).Calendar.Hour),
            new PyOwnerMethod(datetime, "isoformat", (receiver, args, names, values) =>
            {
                var bound = PyBinder.Bind(signature, args, names, values, ["T", "auto"]);
                return ((PyDateTimeValue)receiver).Iso(bound[0], bound[1]);
            }));
    }
}
#endif

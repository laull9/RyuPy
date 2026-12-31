// Closed invariant civil-time format subset; no host strftime, locale, time tuple, or zone callbacks.
using System;
using System.Globalization;
using System.Text;

namespace RyuPy.Runtime;

internal static class PyDateTimeFormat
{
    internal static string Format(DateTime calendar, long microsecond, object? zone, object? format)
    {
        if (format is not string text) throw new PyTypeError("strftime() format must be str");
        if (zone is not null and not PyDateTimeZone)
            throw new PyNotImplementedError("strftime requires a naive value or a native fixed timezone");
        ValidateText(text);
        PyDateTimeZone? fixedZone = zone as PyDateTimeZone;
        var output = new StringBuilder();
        for (int i = 0; i < text.Length; i++)
        {
            char ch = text[i];
            if (ch != '%') { output.Append(ch); continue; }
            if (++i == text.Length) throw Unsupported();
            switch (text[i])
            {
                case '%': output.Append('%'); break;
                // Linux CPython/glibc reference: %Y has no minimum padding below 1000.
                case 'Y': output.Append(calendar.Year.ToString(CultureInfo.InvariantCulture)); break;
                case 'y': output.Append(Digits(calendar.Year % 100, 2)); break;
                case 'm': output.Append(Digits(calendar.Month, 2)); break;
                case 'd': output.Append(Digits(calendar.Day, 2)); break;
                case 'H': output.Append(Digits(calendar.Hour, 2)); break;
                case 'I': output.Append(Digits(calendar.Hour % 12 == 0 ? 12 : calendar.Hour % 12, 2)); break;
                case 'M': output.Append(Digits(calendar.Minute, 2)); break;
                case 'S': output.Append(Digits(calendar.Second, 2)); break;
                case 'f': output.Append(Digits(microsecond, 6)); break;
                case 'j': output.Append(Digits(calendar.DayOfYear, 3)); break;
                case 'w': output.Append(((int)calendar.DayOfWeek).ToString(CultureInfo.InvariantCulture)); break;
                case 'u': output.Append((calendar.DayOfWeek == DayOfWeek.Sunday ? 7 : (int)calendar.DayOfWeek).ToString(CultureInfo.InvariantCulture)); break;
                case 'z':
                    if (fixedZone is not null) AppendOffset(output, fixedZone.Offset);
                    break;
                case 'Z':
                    if (fixedZone is not null)
                    {
                        string name = fixedZone.PythonStr();
                        ValidateText(name);
                        output.Append(name); // A zone name is data, not another format.
                    }
                    break;
                default: throw Unsupported();
            }
        }
        return output.ToString();
    }

    private static string Digits(long value, int width) =>
        value.ToString(width switch { 2 => "D2", 3 => "D3", 6 => "D6", _ => throw new ArgumentOutOfRangeException(nameof(width)) },
            CultureInfo.InvariantCulture);

    private static void AppendOffset(StringBuilder output, long offset)
    {
        long value = Math.Abs(offset), seconds = value / 1000000;
        long fraction = value % 1000000;
        output.Append(offset < 0 ? '-' : '+').Append(Digits(seconds / 3600, 2))
            .Append(Digits(seconds / 60 % 60, 2));
        if (seconds % 60 != 0 || fraction != 0) output.Append(Digits(seconds % 60, 2));
        if (fraction != 0) output.Append('.').Append(Digits(fraction, 6));
    }

    private static void ValidateText(string text)
    {
        for (int i = 0; i < text.Length; i++)
        {
            char ch = text[i];
            if (ch == '\0' || char.IsLowSurrogate(ch)) throw InvalidText();
            if (char.IsHighSurrogate(ch))
            {
                if (i + 1 >= text.Length || !char.IsLowSurrogate(text[i + 1])) throw InvalidText();
                i++;
            }
        }
    }

    private static PyNotImplementedError InvalidText() => new("strftime NUL or isolated surrogate text is not supported");
    private static PyNotImplementedError Unsupported() => new("strftime format directive is not supported");
}

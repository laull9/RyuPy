"""只用于校验过来源的独立 B 工作树；默认产物不启用。"""
from pathlib import Path
import sys

p = Path(sys.argv[1])
s = p.read_text()
i = s.index('    private static PyList SplitUnit')
j = s.index('    private static PyList Whitespace', i)
s = s[:i] + """    private static PyList SplitUnit(string text, char separator)
    {
        int found = text.IndexOf(separator);
        var result = found >= 0 && text.Length - found <= 256
            ? new PyList(text.AsSpan(found + 1).Count(separator) + 2)
            : new PyList();
        int start = 0;
        while (found >= 0)
        {
            result.Append(PyUnicodePoints.Substring(text, start, found - start));
            start = found + 1;
            found = text.IndexOf(separator, start);
        }
        result.Append(PyUnicodePoints.Substring(text, start, text.Length - start));
        return result;
    }

""" + s[j:]
p.write_text(s)

// inspect.cleandoc 接受实现文本协议的对象；不能先强转 str 或绕过真实属性覆盖。
namespace RyuPy.Runtime;

internal static class PyInspectCleanDoc
{
    internal static object? Invoke(object?[] args, string[] names, object?[] values)
    {
        object? doc = PyInspectModule.Arguments("cleandoc", ["doc"], ["pos"], [null], 1, args, names, values)[0];
        object? lines;
        try
        {
            object? expanded = PyOps.CallMethod(doc, "expandtabs", [], [], []);
            lines = PyOps.CallMethod(expanded, "split", ["\n"], [], []);
        }
        catch (PyBaseException error) when (PyExceptionMatch.Match(error, PyType.Get("UnicodeError")))
        {
            return PyNone.Instance;
        }

        // 首行不参与公共缩进计算。保留切片、读取、原地更新的顺序；
        // 即使最小值已为零，后续行的 lstrip 也可能有可见副作用。
        long margin = long.MaxValue;
        var tail = PyIter.Create(PyOps.GetItem(lines, new PySlice(1L, null, null)));
        while (tail.MoveNext())
        {
            object? line = tail.Current();
            long remaining = PyOps.Len(Strip(line));
            if (remaining != 0) margin = System.Math.Min(margin, PyOps.Len(line) - remaining);
        }
        if (PyOps.Truthy(lines))
            PyOps.SetItem(lines, 0L, Strip(PyOps.GetItem(lines, 0L)));
        if (margin != long.MaxValue)
        {
            long count = PyOps.Len(lines);
            for (long i = 1; i < count; i++)
            {
                object? line = PyOps.GetItem(lines, i);
                PyOps.SetItem(lines, i, PyOps.GetItem(line, new PySlice(margin, null, null)));
            }
        }
        // 只去掉两端空行；余下空白和换行前的回车必须保留。
        while (PyOps.Truthy(lines) && !PyOps.Truthy(PyOps.GetItem(lines, -1L)))
            PyOps.CallMethod(lines, "pop", [], [], []);
        while (PyOps.Truthy(lines) && !PyOps.Truthy(PyOps.GetItem(lines, 0L)))
            PyOps.CallMethod(lines, "pop", [0L], [], []);
        return PyOps.CallMethod("\n", "join", [lines], [], []);
    }

    private static object? Strip(object? line) => PyOps.CallMethod(line, "lstrip", [], [], []);
}

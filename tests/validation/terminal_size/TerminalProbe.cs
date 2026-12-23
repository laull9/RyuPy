// 仅试验 Linux x64 的尺寸查询。结果是内部观测记录，绝不作为 os.terminal_size 导出。
using System.Runtime.InteropServices;
using RyuPy.Runtime;

internal readonly record struct Dimensions(object? Columns, object? Lines);

internal static class TerminalProbe
{
    [StructLayout(LayoutKind.Sequential)]
    private struct Winsize
    {
        public ushort Rows, Columns, XPixel, YPixel;
    }

    // 限当前 Debian/Ubuntu x86-64 glibc；不使用宿主 PATH 或用户提供的动态库。
    [DllImport("/lib/x86_64-linux-gnu/libc.so.6", EntryPoint = "ioctl", SetLastError = true)]
    private static extern int GetSize(int fd, nuint request, out Winsize result);

    internal static Dimensions Raw(int fd)
    {
        if (!OperatingSystem.IsLinux() || RuntimeInformation.ProcessArchitecture != Architecture.X64
            || Marshal.SizeOf<Winsize>() != 8)
            throw new PlatformNotSupportedException();
        if (GetSize(fd, 0x5413, out var w) != 0)
            throw new PyOSError(Marshal.GetLastPInvokeError().ToString());
        return new((long)w.Columns, (long)w.Rows);
    }

    // 环境映射可在两次 __getitem__ 之间重绑；int() 使用运行时原有 Unicode/下划线/大整数规则。
    private static object Read(string key)
    {
        try
        {
            var environment = PyModules.Import("os").GetAttr("environ");
            var value = PyOps.GetItem(environment, key);
            return PyOps.CallBuiltin("int", [value], [], [])!;
        }
        catch (PyBaseException ex) when (ex is PyKeyError or PyValueError) { return 0L; }
    }

    private static Dimensions FromFallback(object fallback)
    {
        // os.terminal_size(fallback) 在非终端分支先耗尽整个迭代器，然后才验证长度。
        var items = new List<object?>();
        var iterator = PyIter.Create(fallback);
        while (iterator.MoveNext()) items.Add(iterator.Current());
        if (items.Count != 2) throw new PyTypeError($"os.terminal_size() takes a 2-sequence ({items.Count}-sequence given)");
        return new(items[0], items[1]);
    }

    internal static Dimensions Resolve(object fallback, bool zeroFallsBack, Func<Func<int, Dimensions>> resolveRaw)
    {
        object columns = Read("COLUMNS"), lines = Read("LINES");
        static bool Missing(object x) => x switch
        {
            long n => n <= 0, int n => n <= 0, System.Numerics.BigInteger n => n <= 0,
            _ => throw new InvalidOperationException("not a parsed integer"),
        };
        bool needColumns = Missing(columns), needLines = Missing(lines);
        if (!needColumns && !needLines) return new(columns, lines);
        Dimensions size;
        try
        {
            // 先取函数对象；平台没有该入口时，不访问流或调用 fileno。
            var query = resolveRaw();
            object? stream = PyModules.Import("sys").GetAttr("__stdout__");
            var descriptor = PyOps.CallValue(PyObject.GetAttr(stream, "fileno"), [], [], []);
            // 仅实验传入直接小整数 fd；不宣称完整 os.get_terminal_size 参数协议。
            if (descriptor is not long fd) throw new PyTypeError("expected integer descriptor");
            if (fd < int.MinValue || fd > int.MaxValue) throw new PyOverflowError("descriptor overflow");
            size = query((int)fd);
        }
        catch (PyBaseException ex) when (ex is PyAttributeError or PyValueError or PyOSError)
        {
            size = FromFallback(fallback);
        }

        object? Select(object? value, long index) =>
            zeroFallsBack && !PyOps.Truthy(value) ? PyOps.GetItem(fallback, index) : value;
        return new(needColumns ? Select(size.Columns, 0) : columns, needLines ? Select(size.Lines, 1) : lines);
    }
}

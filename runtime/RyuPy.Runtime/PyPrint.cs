namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>动态print先校验选项，固定本次输出目标；每个write保留用户副作用顺序。</summary>
    private static object? BuiltinPrint(object?[] args, string[] names, object?[] values)
    {
        RejectUnknownKeywords("print", names, "sep", "end", "file", "flush");
        bool flush = Truthy(KeywordValue(names, values, "flush"));
        object? requested = KeywordValue(names, values, "file");
        object? target = requested is null or PyNone ? PySystem.Stdout : requested;
        if (target is null or PyNone) return PyNone.Instance;
        object? sep = KeywordValue(names, values, "sep");
        object? end = KeywordValue(names, values, "end");
        object separator = PrintTextOption(sep, "sep", " ");
        object terminator = PrintTextOption(end, "end", "\n");
        for (int index = 0; index < args.Length; index++)
        {
            if (index > 0) WritePrintOption(target, separator);
            PySystem.WritePrintedObject(target, args[index]);
        }
        WritePrintOption(target, terminator);
        if (flush) PySystem.Flush(target);
        return PyNone.Instance;
    }
    // 验证不调用用户 __str__；实际作为一段输出时才取本次 write、运行转换。
    private static object PrintTextOption(object? value, string name, string defaultValue)
    {
        if (value is null or PyNone) return defaultValue;
        if (value is string or PyStringInstance) return value;
        // 旧外部标量接口独立保留，不从外部类型名伪造本机字符串子类布局。
        if (value is IPyForeignObject or PyInstance { ForeignInstance: not null }) return PyCast.ToStr(value);
        throw new PyTypeError($"{name} must be None or a string, not {PyRepr.TypeName(value)}");
    }

    private static void WritePrintOption(object? target, object value)
    {
        if (value is string text) PySystem.Write(target, text);
        else PySystem.WritePrintedObject(target, value);
    }

    /// <summary>input读取当前标准输入的一行；EOF与空行不同，输出提示后先刷新。</summary>
    private static object BuiltinInput(object?[] args, string[] names)
    {
        RejectUnknownKeywords("input", names);
        if (args.Length > 1) throw new PyTypeError("input expected at most 1 argument");
        if (args.Length > 0) PySystem.WriteStdout(PyRepr.Str(args[0]));
        PySystem.Flush(PySystem.Stdout);
        if (PySystem.Stdin is null or PyNone) throw new PyRuntimeError("input(): lost sys.stdin");
        object? result = CallValue(PyObject.GetAttr(PySystem.Stdin, "readline"), [], [], []);
        string line = PyCast.ToStr(result);
        if (line.Length == 0) throw new PyEOFError("EOF when reading a line");
        if (line.EndsWith("\n", System.StringComparison.Ordinal)) line = line[..^1];
        return line;
    }

}

using RyuPy.Runtime;

PySystem.Initialize("terminal-probe", []);
var sys = PyModules.Import("sys");
var os = PyModules.Import("os");
string mode = args[0];
var events = new List<string>();
void Trace(string s) => events.Add(s);
if (mode.StartsWith("env-")) os.SetAttr("environ", new EnvironmentCase(mode, Trace));
var output = new Descriptor(mode, Trace);
sys.SetAttr("stdout", new Descriptor("trap", Trace));
sys.SetAttr("__stdout__", mode switch
{
    "missing" => new PyStandardStream("missing", null, TextWriter.Null),
    "none" => PyNone.Instance,
    _ => output,
});
object fallback = mode switch
{
    "short" => new PyTuple([91L]),
    "long" => new PyTuple([4L, 5L, 6L]),
    "zero" => new PyTuple([0L, 0L]),
    "invalid" => PyNone.Instance,
    "nonint" => new PyTuple(["other", false]),
    "stream" => new Feed(Trace),
    "default" => new PyTuple([80L, 24L]),
    _ => new PyTuple([91L, 37L]),
};
Func<int, Dimensions> ResolveRaw()
{
    if (mode == "absent") throw new PyAttributeError("os.get_terminal_size");
    return TerminalProbe.Raw;
}
string result;
try
{
    var s = mode == "raw" ? TerminalProbe.Raw(1) : TerminalProbe.Resolve(fallback, args[1] == "312", ResolveRaw);
    result = PyRepr.Repr(s.Columns) + "," + PyRepr.Repr(s.Lines);
}
catch (PyBaseException ex)
{
    result = ex.PyTypeName + (mode == "raw" ? ":" + ex.PyMessage : "");
}
Console.Error.WriteLine(result + "|" + string.Join("/", events));

sealed class Descriptor(string mode, Action<string> trace) : PyNativeObject
{
    public override string TypeName => "Descriptor";
    public override object? GetAttr(string name) => name == "fileno"
        ? PyNativeFunctions.Create(name, [], [], 0, _ =>
        {
            if (mode != "natural") trace("fd");
            return mode switch
            {
                "stdin" => 0L,
                "closed" => throw new PyValueError("closed"),
                "oserror" => throw new PyOSError("unavailable"),
                "trap" => throw new PyRuntimeError("unexpected descriptor"),
                "bad" => "x",
                "huge" => 1L << 40,
                "negative" => -1L,
                _ => 1L,
            };
        }) : throw Missing(name);
}

sealed class EnvironmentCase(string mode, Action<string> trace) : PyNativeObject
{
    public override string TypeName => "EnvironmentCase";
    public override object? GetAttr(string name) => name == "__getitem__"
        ? PyNativeFunctions.Create(name, ["key"], [null], 1, a =>
        {
            var key = (string)a[0]!;
            trace(key);
            if (mode == "env-value") throw new PyValueError("bad value");
            if (mode == "env-type") return PyNone.Instance;
            if (mode == "env-error") throw new PyRuntimeError("unexpected env");
            if (mode == "env-rebind")
            {
                var replacement = new PyDict();
                replacement.Set("LINES", "61");
                PyModules.Import("os").SetAttr("environ", replacement);
                return "123";
            }
            return key == "COLUMNS" ? "0" : "39";
        }) : throw Missing(name);
}

sealed class Feed(Action<string> trace) : IPyIterator
{
    private int position;
    public bool MoveNext() { trace("next"); return ++position <= 2; }
    public object Current() => position == 1 ? 0L : 39L;
}

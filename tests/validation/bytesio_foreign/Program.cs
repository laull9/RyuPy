// Explicit embedding diagnostic: the provider owns io and sys; only the sink is managed.
// This is NOT a CLI mixed-stdlib plan, a native Click pass, or a replacement module.
using RyuPy.CPython;
using RyuPy.Runtime;

static object Attr(object obj, string name) => PyObject.GetAttr(obj, name)!;
static object Call(object fn, params object?[] a) => PyOps.CallValue(fn, a, [], [])!;
static void Check(bool condition, string message)
{
    if (!condition) throw new InvalidOperationException(message);
}
static object?[] Streams() => [PySystem.Stdin, PySystem.Stdout, PySystem.Stderr];
static void Same(object?[] expected, object?[] observed)
{
    for (int i = 0; i < 3; i++) Check(ReferenceEquals(expected[i], observed[i]), "stream identity");
}

if (args.Length != 2 || args[0] is not ("A" or "B")) throw new ArgumentException();
PySystem.Initialize("provider_bytes", []);
var native = Streams();
Bootstrap.Start(Path.GetFullPath(args[1]), ["provider_bytes"]);
try
{
    var active = Streams();
    var sys = PyModules.Import("sys");
    Same(active, [Attr(sys, "stdin"), Attr(sys, "stdout"), Attr(sys, "stderr")]);
    var stock = PyModules.Import("_io");
    var compat = PyModules.Import("click._compat");
    var wrapper = Attr(compat, "_NonClosingTextIOWrapper");
    var adapterType = Attr(compat, "_FixupStream");
    Check(ReferenceEquals(Attr(wrapper, "__base__"), Attr(stock, "TextIOWrapper")), "foreign base");
    Check(ReferenceEquals(Attr(stock, "BytesIO"), Attr(PyModules.Import("io"), "BytesIO")), "stock io");
    foreach (bool managed in new[] { false, true })
    {
        object raw = managed ? PyIO.CreateBytesIO([], [], [])! : Call(Attr(stock, "BytesIO"));
        Check(managed == (raw is PyIOBinary), "wrong sink");
        object stream = PyOps.CallValue(wrapper, [raw, "utf-8", "strict"], ["newline"], [""])!;
        object adapter = Attr(stream, "buffer");
        Check(ReferenceEquals(Attr(adapter, "__class__"), adapterType), "adapter type");
        Check(ReferenceEquals(Attr(adapter, "_stream"), raw), "sink identity");
        Check(PyCast.ToInt64(Call(Attr(stream, "write"), "尾")) == 1, "short text");
        Check(PyOps.Len(Call(Attr(raw, "getvalue"))) == 0, "premature flush");
        bool blocked = managed && args[0] == "A";
        try
        {
            object detached = Call(Attr(stream, "detach"));
            Check(!blocked && ReferenceEquals(detached, adapter), "unexpected detach");
        }
        catch (PyTypeError ex) when (blocked && ex.PyMessage == "a bytes-like object is required, not 'bytes'")
        {
            Check(ReferenceEquals(Attr(stream, "buffer"), adapter), "lost adapter");
            Check(PyOps.Len(Call(Attr(raw, "getvalue"))) == 0 && !PyOps.Truthy(Attr(raw, "closed")), "partial write");
            Console.WriteLine("managed negative: " + ex.PyMessage);
            continue;
        }
        Check(!PyOps.Truthy(Attr(raw, "closed")), "closed sink");
        Check(PyCast.ToInt64(Call(Attr(raw, "write"), new PyBytes([33]))) == 1, "marker");
        object value = Call(Attr(raw, "getvalue"));
        var data = (PyBytes)(value is IPyForeignObject foreign ? foreign.ReadScalar("exact_bytes") : value);
        Check(data.Bytes.SequenceEqual(new byte[] { 0xe5, 0xb0, 0xbe, 33 }), "wrong bytes");
        Console.WriteLine((managed ? "managed" : "stock") + " kept " + Convert.ToHexStringLower(data.Bytes));
    }
    Same(active, Streams());
}
finally { Bootstrap.Stop(); }
Same(native, Streams());

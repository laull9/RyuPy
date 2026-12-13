using RyuPy.Runtime;
PySystem.Initialize("descriptor_private", []);
object Attr(object x, string name) => PyObject.GetAttr(x, name)!;
object Call(object x, params object?[] a) => PyOps.CallValue(x, a, [], [])!;
void Run(string label, object opener, string path, string encoding, string errors)
{
    object f;
    try
    {
        f = PyOps.CallValue(opener, [path, "wt"], ["encoding", "errors"], [encoding, errors])!;
    }
    catch (PyNotImplementedError)
    {
        Console.WriteLine($"{label} {encoding} {errors} unavailable");
        return;
    }
    Console.WriteLine($"{label} {encoding} {errors}");
    var pair = Builtins.StrConcat("\ud83d", "\ude00");
    foreach (var text in new[] { "😀", "\ud800", "\udc80", pair, Builtins.StrConcat3("A😀", pair, "B"), "é", "\n" })
    {
        try { Console.WriteLine("ok " + Call(Attr(f, "write"), text)); }
        catch (PyUnicodeEncodeError error)
        {
            var a = error.Args;
            Console.WriteLine(a.Length == 5
                ? $"error {a[0]} {ReferenceEquals(a[1], text)} {a[2]} {a[3]} {a[4]}"
                : $"missing {a.Length} {error.PyMessage}");
        }
    }
    Call(Attr(f, "close"));
    f = Call(opener, path, "rb");
    var bytes = (PyBytes)Call(Attr(f, "read"));
    Console.WriteLine("raw " + Convert.ToHexStringLower(bytes.Bytes));
    Call(Attr(f, "close"));
}

foreach (var label in new[] { "file", "gzip" })
{
    var opener = Attr(PyModules.Import(label == "file" ? "io" : "gzip"), "open");
    string path = label == "file" ? "one.txt" : "two.gz";
    foreach (var errors in new[] { "strict", "surrogatepass", "surrogateescape", "replace", "ignore" })
        Run(label, opener, path, "utf-8", errors);
    foreach (var encoding in new[] { "ascii", "latin-1" })
        Run(label, opener, path, encoding, "strict");
}

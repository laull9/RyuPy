// 走运行时实际属性、元组、类型、位置/关键字及预绑定入口。没有注册全局 codecs.lookup。
using System;
using RyuPy.Runtime;

static object Get(object item, string key) => PyObject.GetAttr(item, key)!;
static object Call(object function, params object?[] args) => PyOps.CallValue(function, args, [], [])!;
static object Invoke(object self, string method, params object?[] args) => PyOps.CallMethod(self, method, args, [], [])!;
static object At(object item, long i) => PyOps.GetItem(item, i)!;
static string Hex(object value) => Convert.ToHexString(((PyBytes)value).Span);
static bool Is(object x, object cls) => (bool)PyOps.CallBuiltin("isinstance", [x, cls], [], [])!;
static bool Same(object a, object b) => ReferenceEquals(a, b);
static bool Equal(object a, object b) => PyOps.Compare(PyOps.Eq, a, b);
static void Assert(bool value) { if (!value) throw new InvalidOperationException("private object control"); }
static void Expected(Action body)
{
    try { body(); }
    catch (PyBaseException e) { Console.WriteLine($"{e.PyTypeName}:{e.PyMessage}"); return; }
    throw new InvalidOperationException("required exception");
}

var registry = new Utf8Registry();
var k = registry.Find("utf-8")!;
Assert(Same(PyObject.TypeOf(k), Utf8Info.Type) && Same(Get(k, "__class__"), Utf8Info.Type));
Assert(Is(k, Utf8Info.Type) && Is(k, PyType.Get("tuple")) && PyOps.Len(k) == 4);
Assert((bool)PyOps.CallBuiltin("issubclass", [Utf8Info.Type, PyType.Get("tuple")], [], [])!);
Assert(!Is(new PyTuple(k.Items), Utf8Info.Type));
Assert(PyRepr.Repr(k).StartsWith("<codecs.CodecInfo object for encoding utf-8 at 0x", StringComparison.Ordinal));
Assert(Equal(At(k, -1), Get(k, "streamwriter")) && (bool)Get(k, "_is_text_encoding"));
Console.WriteLine($"{Get(Utf8Info.Type, "__module__")}.{Get(Utf8Info.Type, "__name__")} {PyOps.Len(k)} {Get(k, "name")}");
var copy = Call(Utf8Info.Type, At(k, 0), At(k, 1));
Assert(PyOps.Len(copy) == 4 && At(copy, 2) is PyNone && At(copy, 3) is PyNone && Get(copy, "name") is PyNone);
var alias = registry.Find("utf8")!;
Assert(!Same(alias, k) && Equal(alias, k));
Assert(Equal(PyOps.CallBuiltin("hash", [alias], [], [])!, PyOps.CallBuiltin("hash", [k], [], [])!));
Assert(!Same(new Utf8Registry().Find("utf-8")!, k));
var seen = new System.Collections.Generic.List<Utf8Info>();
foreach (string label in new[] { "utf-8", "UTF 8", "utf_8", "u8", "utf", "utf8", "utf8_ucs2", "utf8.ucs2", "utf8_ucs4", "cp65001", "utf八8" })
{
    var other = registry.Find(label)!;
    Assert(Equal(k, other) && Same(other, registry.Find("!!" + label + "!!!")!));
    seen.Add(other);
    Console.WriteLine($"{label}:{seen.FindIndex(o => Same(o, other))}:{Get(other, "name")}");
}
Assert(!Same(registry.Find("utf8.ucs2")!, registry.Find("utf8_ucs2")!));
string[] slots = ["encode", "decode", "streamreader", "streamwriter", "incrementalencoder", "incrementaldecoder"];
for (int i = 0; i < slots.Length; i++)
{
    var slot = Get(k, slots[i]);
    Assert(Same(slot, Get(alias, slots[i])) && (i >= 4 || Same(slot, At(k, i))));
    Assert((bool)PyOps.CallBuiltin("callable", [slot], [], [])!);
    Console.WriteLine($"{slots[i]}:{Get(slot, "__module__")}.{Get(slot, "__name__")}");
}
Assert(Equal(Invoke(k, "count", At(k, 0)), 1L) && Equal(Invoke(k, "index", At(k, 1)), 1L));
var slice = PyOps.GetItem(k, new PySlice(null, null, null))!;
Assert(Same(PyObject.TypeOf(slice), PyType.Get("tuple")) && Equal(slice, k));
Expected(() => PyOps.SetItem(k, 0L, PyNone.Instance));
var saved = PyOps.PrepareMethod(k, "encode")!;
object encoded = Call(saved, "𝄞字");
var bytes = At(encoded, 0);
object decoded = PyOps.CallValue(Get(k, "decode"), [], ["input", "errors"], [bytes, "strict"])!;
Console.WriteLine($"{Hex(bytes)}:{At(encoded, 1)}:{At(decoded, 0)}:{At(decoded, 1)}");
Assert(Equal(encoded, Invoke(k, "encode", "𝄞字")));
var d = Call(Get(k, "incrementaldecoder"));
var e = Call(Get(k, "incrementalencoder"));
Assert(Same(PyObject.TypeOf(d), Get(k, "incrementaldecoder")) && !Is(d, Get(k, "incrementalencoder")));
Assert(Equal(Invoke(e, "encode", "𝄞字", true), bytes));
Assert(Equal(Invoke(e, "getstate"), 0L));
Assert(Equal(Invoke(d, "decode", new PyBytes([0xe4])), ""));
var state = Invoke(d, "getstate");
Expected(() => Invoke(d, "decode", new PyBytes([65]), true));
Assert(Equal(state, Invoke(d, "getstate")));
Invoke(d, "reset");
Invoke(d, "setstate", state);
Console.WriteLine($"{Hex(At(state, 0))}:{At(state, 1)}:{Invoke(d, "decode", new PyBytes([0xb8, 0xad]), true)}");
var stream = PyIO.CreateBytesIO([], [], [])!;
var reader = Call(At(k, 2), stream);
var writer = Call(At(k, 3), stream);
Assert(Same(Get(reader, "stream"), stream) && Same(Get(writer, "stream"), stream));
Assert(Same(PyObject.TypeOf(reader), At(k, 2)) && Same(PyObject.TypeOf(writer), At(k, 3)));
Invoke(writer, "write", "𝄞字");
Invoke(reader, "seek", 0L);
Console.WriteLine($"{Hex(Invoke(stream, "getvalue"))}:{Invoke(reader, "read", 1L)}:{Invoke(reader, "read")}");
PyObject.SetAttr(k, "name", "changed");
Assert(Equal(Get(registry.Find("utf_8")!, "name"), "changed") && Equal(Get(alias, "name"), "utf-8"));
PyObject.SetAttr(k, "encode", "shadow");
Assert(Same(saved, At(k, 0)) && Equal(Get(k, "encode"), "shadow") && Equal(Call(saved, "𝄞字"), encoded));
PyObject.DelAttr(k, "encode");
Expected(() => Get(k, "encode"));
Assert(Same(saved, At(k, 0)));
((PyDict)Get(k, "__dict__")).Set("encode", saved);
Assert(Same(saved, Get(k, "encode")));
Expected(() => Call(saved, new PyBytes([65])));
Expected(() => Call(saved, PyNone.Instance));
Expected(() => Call(saved));
Expected(() => Call(saved, "x", 3L));
Expected(() => Call(At(k, 1), bytes, 3L));
Expected(() => Call(At(k, 1)));
Expected(() => PyOps.CallValue(saved, ["x"], ["errors"], ["strict"]));
Expected(() => Call(At(k, 1), "x"));
Expected(() => Call(At(k, 1), new PyBytes([0xe4])));
Expected(() => registry.Find("a\0"));
Expected(() => registry.Find("𐐀\ud800"));
Expected(() => registry.Find(PyNone.Instance));
foreach (var key in new[] { "utf.8", "ascii", "latin-1", "utf-8-sig", "custom" })
    Assert(registry.Find(key) == null);
Expected(() => Call(saved, "A", "ignore"));
Expected(() => Invoke(reader, "read", 1L, -1L, true));
Assert(!PyCodecs.CreateAttributes().ContainsKey("lookup"));

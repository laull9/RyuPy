using RyuPy.Runtime;
PySystem.Initialize("terminal-record", []);
object type = PyModules.ImportAttr("os", "terminal_size")!;
object query = PyModules.ImportAttr("shutil", "get_terminal_size")!;
object Get(object value, string attr) => PyObject.GetAttr(value, attr)!;
object Call(object target, params object?[] a) => PyOps.CallValue(target, a, [], [])!;
void Check(bool ok) { if(!ok) throw new Exception("contract failure"); }
void Denied(Action action)
{
    try { action(); }
    catch (PyBaseException e) { Console.Error.WriteLine($"{e.PyTypeName}:{e.PyMessage}"); return; }
    throw new Exception("unexpected success");
}

object fallback = new PyTuple([91L,37L]);
object value = PyOps.CallValue(query, [], ["fallback"], [fallback])!;
Check(ReferenceEquals(Get(value,"__class__"),type) && ReferenceEquals(PyObject.TypeOf(value),type));
Check((bool)PyOps.CallBuiltin("issubclass",[type,PyType.Get("tuple")],[],[])!);
Check((bool)PyOps.CallBuiltin("isinstance",[value,type],[],[])!);
Check((bool)PyOps.CallBuiltin("isinstance",[value,PyType.Get("tuple")],[],[])!);
Check(!(bool)PyOps.CallBuiltin("isinstance",[fallback,type],[],[])!);
Check(ReferenceEquals(Get(type,"__base__"),PyType.Get("tuple")));
Check(Equals(Get(type,"n_fields"),2L) && Equals(Get(type,"n_sequence_fields"),2L) && Equals(Get(type,"n_unnamed_fields"),0L));
Check(Equals(Get(value,"columns"),PyOps.GetItem(value,0L)) && Equals(Get(value,"lines"),PyOps.GetItem(value,-1L)));
object widths = PyOps.GetItem(value,new PySlice(PyNone.Instance,PyNone.Instance,1L))!;
Check(widths.GetType()==typeof(PyTuple) && PyHash.Equal(widths,value));
Check(PyOps.Len(value)==2 && Equals(PyOps.CallBuiltin("hash",[value],[],[]),PyOps.CallBuiltin("hash",[widths],[],[])));
object rebuilt = Call(type,widths);
Check(!ReferenceEquals(value,rebuilt) && PyHash.Equal(rebuilt,value));
Console.Error.WriteLine(PyRepr.Repr(value));
Console.Error.WriteLine(PyRepr.Str(Call(type,"AB")));
Console.Error.WriteLine(PyRepr.Repr(PyOps.CallValue(type,[],["sequence","dict"],
    [new PyList([false,"test"]), new PyDict()])!));
Console.Error.WriteLine(PyRepr.Repr(Call(Get(value,"__reduce__"))));
Console.Error.WriteLine(PyRepr.Repr(Get(type,"__match_args__")));
Check(Equals(Call(Get(value,"index"),Get(value,"columns")),0L));
Check(Equals(PyOps.CallMethod(value,"count",[Get(value,"lines")],[],[]),1L));
Denied(()=>Call(type));
Denied(()=>Call(type,PyNone.Instance));
Denied(()=>Call(type,new PyList([1L])));
Denied(()=>Call(type,widths,PyNone.Instance));
Denied(()=>PyObject.SetAttr(value,"columns",1L));
Denied(()=>PyObject.DelAttr(value,"lines"));
Denied(()=>Get(value,"width"));
try { Get(new PyStandardStream("<stdout>",null,TextWriter.Null),"fileno"); throw new Exception("fake descriptor"); }
catch(PyAttributeError) { }
var sys = PyModules.Import("sys");
object? saved = sys.GetAttr("__stdout__");
try
{
    sys.SetAttr("__stdout__",new ForeignFd());
    if (Environment.GetEnvironmentVariable("COLUMNS")==null && Environment.GetEnvironmentVariable("LINES")==null)
    try { Call(query); throw new Exception("private descriptor escaped"); }
    catch(PyNotImplementedError) { }
}
finally { sys.SetAttr("__stdout__",saved); }
Check(Equals(Call(Get(PyModules.ImportAttr("sys","__stdout__")!, "fileno")),1L));
sealed class ForeignFd : PyNativeObject
{
    public override string TypeName => "ForeignFd";
    public override object? GetAttr(string name) => name=="fileno"
        ? PyNativeFunctions.Create(name,[],[],0,_=>3L) : throw Missing(name);
}

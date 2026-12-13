using RyuPy.Runtime;
PySystem.Initialize("io_borders", []);
object Attr(object x,string k)=>PyObject.GetAttr(x,k)!;
object Call(object x,params object?[] a)=>PyOps.CallValue(x,a,[],[])!;
object Module(string key)=>PyModules.Import(key);
var io=Module("io");
object Io(string key)=>Attr(io,key);
string Status(Action action)
{
    try { action();return "ok"; }
    catch(PyBaseException ex){return ex.PyTypeName;}
}
var wrapper=Io("TextIOWrapper");
if(args.SequenceEqual(["A"]))
{
    foreach(var name in new[]{"__base__", "__bases__", "__mro__", "mro", "__class__"})
        Console.WriteLine(name+" "+Status(()=>Attr(wrapper,name)));
    return;
}
if(!args.SequenceEqual(["B"]))throw new Exception("arm");
var text=Attr(wrapper,"__base__");
var root=Attr(text,"__base__");
var bufferBase=Attr(Io("BytesIO"),"__base__");
object[] classes=[wrapper,text,root,Io("StringIO"),Io("BytesIO"),bufferBase,Io("IOBase"),Io("TextIOBase"),Io("BufferedIOBase")];
void Print(params string[] parts)=>Console.WriteLine(string.Join(" ",parts));
Print("_io",Status(()=>Module("_io")),"abc.ABCMeta",Status(()=>Attr(Module("abc"),"ABCMeta")));
foreach(var cls in classes)
{
    string name=(string)Attr(cls,"__name__");
    var mro=(PyTuple)Attr(cls,"__mro__");
    var bases=(PyTuple)Attr(cls,"__bases__");
    object method=Attr(cls,"mro");
    Print(name,"meta", (string)Attr(PyObject.TypeOf(cls),"__name__"),Status(()=>Attr(cls,"__class__")));
    foreach(string field in new[]{"__mro__","__bases__","__base__","__class__","custom_xyz"})
    {
        object value=field switch{"__class__"=>PyObject.TypeOf(cls),"custom_xyz"=>1L,_=>Attr(cls,field)};
        Print(name,field,Status(()=>PyObject.SetAttr(cls,field,value)),Status(()=>PyObject.DelAttr(cls,field)));
    }
    Print(name,"item",Status(()=>PyOps.SetItem(mro,0L,1L)),Status(()=>PyOps.SetItem(bases,0L,1L)));
    Print(name,"mro",Status(()=>Call(method,cls)),Status(()=>Call(method,42L)),
        Status(()=>PyOps.CallValue(method,[],["x"],[1L])),Status(()=>Attr(method,"__self__")),
        ReferenceEquals(method,Attr(cls,"mro")).ToString(),Status(()=>PyObject.SetAttr(method,"custom_xyz",1L)),
        Status(()=>Attr(Attr(cls,"mro"),"custom_xyz")));
    if(!ReferenceEquals(mro.Items[0],cls)|| !ReferenceEquals(bases.Items[0],Attr(cls,"__base__")))throw new Exception("mutable");
}
var path=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString());
try
{
    object Open(string mode,long buffering=-1)=>PyIO.Open([path,mode,buffering],[],[])!;
    object Gz(string mode)=>Call(Attr(Module("gzip"),"open"),path,mode);
    object Invoke(object s,string name,params object?[] args)=>PyOps.CallMethod(s,name,args,[],[])!;
    void Probe(string name,object s)
    {
        var actual=PyObject.TypeOf(s);
        string type=(string)Attr(actual,"__name__");
        Print(name,type,Status(()=>Io(type)),ReferenceEquals(actual,wrapper).ToString(),
            PyRepr.Str(PyOps.CallBuiltin("isinstance",[s,Io("IOBase")],[],[])),
            PyRepr.Str(PyOps.CallBuiltin("isinstance",[s,Io("BufferedIOBase")],[],[])));
        Invoke(s,"close");
    }
    var gz=Gz("wt");Invoke(gz,"write","尾");Invoke(gz,"close");
    var reader=Gz("rt");
    Print("gzip-read",PyRepr.Str(Invoke(reader,"read")));
    Probe("gzip",reader);
    Probe("file",Open("rb",0));Probe("reader",Open("rb"));Probe("writer",Open("wb"));Probe("random",Open("rb+"));Probe("text",Open("rt"));
}
finally{File.Delete(path);}

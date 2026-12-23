// 同访问器经旧ABI重登记，不能越过真实失败代；独立访问器和无回入重试是阴性对照。
using RyuPy.Runtime;
internal static class Program
{
    private const string Reason="retry of an observed failed static module requires independent execution state";
    private static object? GetA(string name)=>name;
    private static object? GetB(string name)=>name;
    private static void Set(PyModule module,string name,object? value){}
    private static int runs;
    private static PyModule? old;
    private static readonly PyValueError First=new("first-real-exception");
    private static void Start(){
        if(++runs==1){old=PyModules.Import("origin"); throw First;}
    }
    private static void Block(string name) {
        try {PyModules.Import(name);throw new Exception("retry executed");}
        catch(PyNotImplementedError e) when (e.Message==Reason){}
    }
    private static int Main(){
        string path=Path.GetFullPath("origin.py");
        PyModules.RegisterSourceLocated("origin","","origin.py",1,path,true,false,Start,GetA,Set);
        try{PyModules.Import("origin");throw new Exception("expected original error");}
        catch(PyValueError e) when(ReferenceEquals(e,First)){}
        if(old==null||PyModules.TryCached("origin",out _)) throw new Exception("bad cleanup");
        Block("origin");
        PyModules.Register("shared","","alias.py",Start,GetA,Set);
        Block("shared");
        PyModules.RegisterSourceLocated("origin","","other.py",1,path,true,false,Start,GetB,Set);
        var fresh=PyModules.Import("origin");
        if(ReferenceEquals(fresh,old)||runs!=2)throw new Exception("unrelated registration affected");
        Console.WriteLine("original-error, cached-empty, same-code-refused, independent-source-ok");return 0;
    }
}

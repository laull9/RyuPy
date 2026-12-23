// 同访问器经旧ABI重登记，不能越过真实失败代；独立访问器和无回入重试是阴性对照。
using RyuPy.Runtime;
internal static class Program
{
    private const string Reason="retry of an observed failed static module requires independent execution state";
    private static object? GetA(string name)=>name;
    private static object? GetB(string name)=>name;
    private static void Set(PyModule module,string name,object? value){}
    private static object? GetC(string name)=>name;
    private static object? GetD(string name)=>name;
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
        PyModules.RegisterRetryAwareSourceLocated("origin","","origin.py",1,path,true,false,Start,GetA,Set);
        try{PyModules.Import("origin");throw new Exception("expected original error");}
        catch(PyValueError e) when(ReferenceEquals(e,First)){}
        if(old==null||PyModules.TryCached("origin",out _)) throw new Exception("bad cleanup");
        Block("origin");
        PyModules.Register("shared","","alias.py",Start,GetA,Set);
        Block("shared");
        PyModules.RegisterSourceLocated("origin","","other.py",1,path,true,false,Start,GetB,Set);
        var fresh=PyModules.Import("origin");
        if(ReferenceEquals(fresh,old)||runs!=2)throw new Exception("unrelated registration affected");
        int legacyRuns=0;
        PyModules.RegisterSourceLocated("legacy","","legacy.py",1,path,true,false,() => {
            PyModules.Import("legacy");
            if(++legacyRuns==1)throw First;
        },GetC,Set);
        try{PyModules.Import("legacy");throw new Exception("old ABI false success");}
        catch(PyValueError e) when(ReferenceEquals(e,First)){}
        PyModules.Import("legacy");
        if(legacyRuns!=2)throw new Exception("old ABI changed");
        int callableRuns=0;
        PyModules.RegisterCallableRetrySourceLocated("code","","separate.py",1,path,true,false,() => {
            if(++callableRuns==1)throw First;
        },GetD,Set);
        try{PyModules.Import("code");throw new Exception("expected first callable failure");}
        catch(PyValueError e) when(ReferenceEquals(e,First)){}
        if(PyModules.TryCached("code",out _))throw new Exception("failed callable cached");
        PyModules.Register("samecode","","alias.py",Start,GetD,Set);
        foreach(string name in new[]{"code","samecode"}) {
            try{PyModules.Import(name);throw new Exception("mixed callable generations");}
            catch(PyNotImplementedError e) when(e.Message=="retry of a failed static module with unproven callable ownership requires independent execution state"){}
        }
        if(callableRuns!=1||runs!=2)throw new Exception("stale code executed");
        Console.WriteLine("callable-guard-ok, original-error, cached-empty, same-code-refused, independent-source-ok, old-abi-ok");return 0;
    }
}

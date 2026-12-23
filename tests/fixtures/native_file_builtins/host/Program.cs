using RyuPy.Runtime;
static class Host {
    static void Check(bool ok) { if (!ok) throw new InvalidOperationException("incorrect native builtins authority"); }
    static void Refuse(Action action,string text) {
        try { action(); throw new InvalidOperationException("operation unexpectedly accepted"); }
        catch (PyNotImplementedError error) { Check(error.Message.Contains(text,StringComparison.Ordinal)); }
    }
    static string PathFor(string n) => Path.GetFullPath(n + ".py");
    static void Register(string name, Action execute,long kind=1) {
        var values = new Dictionary<string,object?>();
        PyModules.RegisterSourceLocated(name,"",name+".py",kind,PathFor(name),true,false,()=>execute(),
            key=>values.TryGetValue(key,out var v)?v:throw new PyAttributeError(key),(_,key,v)=>values[key]=v);
    }
    static void Main(string[] args) {
        string mode=args[0]; PyDict? retained=null; PyModule? original=null;
        if (mode=="forged-cache") {
            PyModules.Register("builtins","", "forged",()=>{},_=>1L,(_,_,_)=>{});
            _=PyModules.Import("builtins");
        }
        PyNativeModules.Register();
        if (mode=="forged-reg") PyModules.RegisterNative("builtins",new(){["marker"]=1L});
        if (mode=="dirty") {
            PyModules.RegisterInstanceSourceLocated("ordinary","","ordinary.py",1,PathFor("ordinary"),false,context=>{
                retained=(PyDict)PyModuleInstances.LoadName(context,"__builtins__")!;
            });
            _=PyModules.Import("ordinary");retained!.Set("len",71L);
        }
        Register("__main__",()=>{
            if(mode is "happy" or "abort") {
                original=(PyModule)PyModules.NativeFileBuiltins("__main__");
                Check(ReferenceEquals(original,PyModules.Import("builtins")));
                retained = (PyDict)original.GetAttr("__dict__")!;
                Check(ReferenceEquals(retained.Get("len"),original.GetAttr("len")));
                Refuse(()=>retained.Clear(),"canonical builtins dictionary");
                Refuse(()=>PyModules.NativeFileBuiltins("__main__"),"original native builtins");
                if(mode=="abort") throw new PyValueError("body aborted");
            } else _=PyModules.NativeFileBuiltins("__main__");
        },mode=="unlocated"?0:1);
        if(mode=="happy") PyModules.RunMain();
        else if(mode=="abort") {try { PyModules.RunMain();throw new InvalidOperationException(); }catch(PyValueError){} }
        else if(mode=="forged-cache") Refuse(PyModules.RunMain,"cache was replaced");
        else if(mode=="dirty") { Refuse(PyModules.RunMain,"changed before"); Check((long)retained!.Get("len")! == 71L);Check(!PyModules.TryCached("builtins",out _)); }
        else Refuse(PyModules.RunMain,"original native builtins");
        if(mode is "happy" or "abort") {
            retained!.Set("post-run",13L);Check(retained.DeleteIfPresentForHost());
            try { _=original!.GetAttr("__dict__");throw new InvalidOperationException(); }catch(PyAttributeError){}
        }
        Refuse(()=>PyModules.NativeFileBuiltins("__main__"),"original native builtins");
        Console.WriteLine(mode+" ok");
    }
    static bool DeleteIfPresentForHost(this PyDict d) { bool had=d.TryGet("post-run",out _);d.Delete("post-run");return had; }
}

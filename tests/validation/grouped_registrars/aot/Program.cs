// Independent test-only NativeAOT ABI consumer; not a RyuPy admitted source product.
using System;
using RyuPy.Runtime;
static class Program
{
    static void Check(bool v){if(!v)throw new Exception("grouped static host failed");}
    static void Missing(string name){bool absent=false;try{_ = PyModules.Import(name);}catch(PyModuleNotFoundError){absent=true;}Check(absent);}
    public static void Main()
    {
        PySystem.InitializeClosedNativeCorePlan("grouped-native-host.py",[]);
        PySystem.RegisterClosedNativePlanRegexTextWrap();
        PySystem.RegisterClosedNativePlanCollections();
        PySystem.RegisterClosedNativePlanTypes();
        PySystem.RegisterClosedNativePlanFunctools();
        PySystem.RegisterClosedNativePlanContextTyping();
        PySystem.RegisterClosedNativePlanFuture();
        PySystem.RegisterClosedNativePlanDateTime();
        PySystem.RegisterClosedNativePlanString();
        PySystem.RegisterClosedNativePlanWarnings();
        PySystem.RegisterClosedNativePlanOs();
        PySystem.FinishClosedNativeRegistrationPlan(4093);
        Check(ReferenceEquals(PyModules.Import("os").GetAttr("path"),PyModules.Import("os.path")));
        Check(ReferenceEquals(PyModules.Import("collections").GetAttr("abc"),PyModules.Import("collections.abc")));
        Check(PyModules.Import("functools").GetAttr("lru_cache") is not null);
        Check(PyModules.Import("typing").GetAttr("Any") is not null);
        Missing("sqlite3");Missing("math");Missing("importlib");
        Console.WriteLine("grouped-static-host-ok");
    }
}

using System;
static class PySqlite { public static readonly string[] Errors = ["a", "b"]; }
static class PyExceptionHierarchy {
    private static readonly (string Category,string Qualified)[] Kinds = [("a","x.a"),("b","x.b")];
    public static ReadOnlySpan<(string Category,string Qualified)> DbApiExceptionNames => Kinds;
}
static class PyExceptionMatch {
    static PyExceptionMatch() {
#if OLD
        foreach (var a in PySqlite.Errors) GC.KeepAlive(a);
#else
        foreach (var (_, a) in PyExceptionHierarchy.DbApiExceptionNames) GC.KeepAlive(a);
#endif
    }
}
static class PySystem {
    public static void InitializeCompiledBase(string path,string[] args) { GC.KeepAlive(path); }
    public static void InitializeClosedNativeCore(string path,string[] args) { GC.KeepAlive(path); }
    public static void RegisterClosedNativeMath() { }
    public static void FinishClosedNativeRegistration() { }
}
static class Program {
    static void SetFile(string name) { GC.KeepAlive(name); }
#if !OLD
    static void __init_closed_native(string path,string[] args) {
        PySystem.InitializeClosedNativeCore(path,args);
        PySystem.RegisterClosedNativeMath();
        PySystem.FinishClosedNativeRegistration();
    }
#endif
    static int Main(string[] args) {
        SetFile("source");
        try {
#if OLD
            PySystem.InitializeCompiledBase("real-source", args);
#else
            __init_closed_native("real-source",args);
#endif
            return 0;
        }
        catch(Exception) { return 1; }
    }
}

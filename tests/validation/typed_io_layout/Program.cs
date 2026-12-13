// 仅独立隔离验证：不安装 CPython 模块提供器，不改变普通产品入口。
using System;
using System.IO;
using System.Reflection;
using RyuPy.CPython;
using RyuPy.CPython.Tests;
using RyuPy.Runtime;

void Snapshot(string stage)
{
    Native.rp_carrier_stats(out long live, out long total);
    File.AppendAllText(args[3], $"{stage}\t{live}\t{total}\n");
}

if (args.Length != 4 || args[2] is not ("none" or "root" or "raw-control" or "utf8"))
    throw new ArgumentException("host.json entry.dll none|root|raw-control|utf8 phases.tsv");
using var host = CPythonHost.Start(args[0], [args[1]]);
Snapshot("host");
#if !CARRIER_CONTROL
PyNativeModules.Register();
Snapshot("stdlib");
#endif
PyForeignClassBridge.Install(host);
Snapshot("bridge");
Symbol.Start();
Snapshot("freeze");
try
{
#if CARRIER_CONTROL
    PyNativeModules.Register();
    Snapshot("stdlib");
#endif
    if (args[2] != "none")
        PyModules.Import("io").SetAttr("TextIOWrapper", Symbol.Root());
    if (args[2] == "raw-control")
        PyModules.Import("codecs").SetAttr("lookup", Symbol.RawControl());
    if (args[2] == "utf8")
        PyModules.Import("codecs").SetAttr("lookup", Symbol.Lookup());
    if (PyProvider.Current is not null) throw new Exception("unexpected module provider");
    // 仅 JIT：负例先载入同名程序集，验证后续代码不会误用旧入口。静态宿主整段删除。
    if (Environment.GetEnvironmentVariable("IO_TEST_PRELOAD") == "1")
        Assembly.LoadFrom(Path.Combine(AppContext.BaseDirectory, Path.GetFileName(args[1])));
    var entry = Assembly.LoadFrom(args[1]).EntryPoint!;
    if (!String.Equals(Path.GetFullPath(args[1]), entry.Module.Assembly.Location, StringComparison.Ordinal))
    {
        Console.Error.WriteLine("another assembly shadowed the requested PE");
        Environment.ExitCode = 1;
        return;
    }
    Snapshot("pre-entry");
    var code = entry.Invoke(null, entry.GetParameters().Length == 0 ? null : [Array.Empty<string>()]);
    Snapshot("post-entry");
    if (code is int rc) Environment.ExitCode=rc;
}
finally
{
    for (int i=0; i<4;i++) {GC.Collect();GC.WaitForPendingFinalizers();host.DrainReferences();}
    Snapshot("gc");
    Symbol.Stop();
    Snapshot("stop");
}

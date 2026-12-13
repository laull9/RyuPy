using System;
using System.Reflection;
using RyuPy.CPython;
using RyuPy.Runtime;
// 观察器只附着在启动阶段，所有桥调用原参数透传；不加载任何业务程序集。
using var host = CPythonHost.Start(args[0], ["no-app"]);
var bridge = DispatchProxy.Create<IPyForeignClassBridge, Counter>();
((Counter)bridge).Host = host;
PyForeignClassBridge.Install(bridge);
try
{
    PyNativeModules.Register();
}
finally
{
    PyForeignClassBridge.Remove(bridge);
}
class Counter : DispatchProxy
{
    public CPythonHost Host = null!;
    protected override object? Invoke(MethodInfo? method, object?[]? args)
    {
        Native.rp_carrier_stats(out long live, out long n);
        object? value = method!.Invoke(Host, args);
        Native.rp_carrier_stats(out long now, out long total);
        string who = args is [PyClass cls, string name, _, bool del] ? cls.Name + "." + name + ":" + del : "-";
        Console.WriteLine($"{method.Name}\t{who}\t{n}\t{total}\t{live}\t{now}");
        return value;
    }
}

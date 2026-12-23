var trueIo = PyModules.ImportAttr("io", "IOBase");
var trueText = PyModules.ImportAttr("io", "TextIOBase");
var token = PyRuntimeBases.ForDeclaration(root);
var lookup = PyModules.ImportAttr("codecs", "lookup");
var cached = PyOps.CallValue(lookup, ["utf-8"], [], []);
void CheckFalse(object? obj)
{
    if (obj is not false) throw new Exception("unexpected subtype acceptance");
}
void CheckTrue(object? obj)
{
    if (obj is not true) throw new Exception("missing subtype");
}
foreach (var actual in new[] {trueIo,trueText,root})
{
    var target=(PyNativeType)actual!;
    var forged=new PyNativeType(target.Name,target.Module,null,x=>true);
    Reject(()=>PyRuntimeBases.ForDeclaration(forged));
    CheckFalse(PyOps.CallBuiltin("issubclass",[leaf,forged],[],[]));
    CheckTrue(PyOps.CallBuiltin("issubclass",[leaf,target],[],[]));
}
void CheckGuard()
{
    Reject(()=>PyRuntimeBases.ForDeclaration(root));
    Reject(()=>PyOps.PrepareRuntimeDerivedClass("cross",[token]));
    Reject(()=>PyOps.CallValue(lookup,["utf-8"],[],[]));
    Reject(()=>new PyInstance(mid));
}
var provider=System.Reflection.DispatchProxy.Create<IPyModuleProvider,NoCalls>();
PyProvider.Install(provider);
try { CheckGuard(); }
finally { PyProvider.Remove(provider); }
var bridge=System.Reflection.DispatchProxy.Create<IPyForeignClassBridge,NoCalls>();
PyForeignClassBridge.Install(bridge);
try { CheckGuard(); }
finally { PyForeignClassBridge.Remove(bridge); }
Same(cached,PyOps.CallValue(lookup, ["utf-8"],[],[]));
Same(root,PyObject.TypeOf(stream));
Console.WriteLine("detached carriers, spoofing, stream and cache identity OK");
public class NoCalls:System.Reflection.DispatchProxy
{
    protected override object? Invoke(System.Reflection.MethodInfo? method,object?[]? args)
        =>throw new Exception("unexpected provider call: " + method?.Name);
}

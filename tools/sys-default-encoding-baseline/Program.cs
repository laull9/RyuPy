using System;
using RyuPy.Runtime;

static void Need(bool condition, string label)
{
    if (!condition) throw new Exception(label);
}

PySystem.Initialize("sys-default-encoding.py", []);
var sys = PyModules.Import("sys");
var saved = sys.GetAttr("getdefaultencoding");
Need(saved is PyFunction, "native function");
Need(Equals(PyOps.CallValue(saved, [], [], []), "utf-8"), "first native default");
PySystem.Initialize("sys-default-encoding.py", []);
Need(ReferenceEquals(PyModules.Import("sys"), sys), "native sys identity");
Need(ReferenceEquals(sys.GetAttr("getdefaultencoding"), saved), "first-only callable preserved");
var rebound = PyNativeFunctions.Create("test_rebound", [], [], 0, static _ => "rebound");
try
{
    sys.SetAttr("getdefaultencoding", rebound);
    PySystem.Initialize("sys-default-encoding.py", []);
    Need(ReferenceEquals(sys.GetAttr("getdefaultencoding"), rebound), "reinit preserves rebound callable");
    Need(Equals(PyOps.CallValue(rebound, [], [], []), "rebound"), "rebound result");
    Need(Equals(PyOps.CallValue(saved, [], [], []), "utf-8"), "saved original");
    bool pos = false, kw = false;
    try { PyOps.CallValue(saved, [1L], [], []); }
    catch (PyTypeError) { pos = true; }
    try { PyOps.CallValue(saved, [], ["encoding"], ["ascii"]); }
    catch (PyTypeError) { kw = true; }
    Need(pos && kw, "native binder rejects arguments");
}
finally { sys.SetAttr("getdefaultencoding", saved); }
Need(ReferenceEquals(sys.GetAttr("getdefaultencoding"), saved), "restored exact original");
Console.WriteLine("SYS_NATIVE_FIRST_REINIT_REBIND_OK");

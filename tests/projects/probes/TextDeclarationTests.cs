// B 独立进程，从公开 ABI 证明声明身份；不借测试程序集访问内部类。
using System;
using System.IO;
using RyuPy.Runtime;

static void Reject(Action action)
{
    try { action(); }
    catch (PyNotImplementedError) { return; }
    throw new InvalidOperationException("missing declaration guard");
}
static void Same(object? a, object? b)
{
    if (!ReferenceEquals(a, b)) throw new InvalidOperationException("identity mismatch");
}
static PyClass Child(string name, object parent)
{
    var cls = (PyClass)PyOps.PrepareRuntimeDerivedClass(name, [PyRuntimeBases.ForDeclaration(parent)]);
    PyOps.FinalizeOrdinaryClass(cls);
    return cls;
}
PyNativeModules.Register();
var root = (PyNativeType)PyModules.ImportAttr("io", "TextIOWrapper")!;
var capture = new StringWriter();
var stream = new PyStandardStream("capture", null, capture);
Same(root, PyObject.TypeOf(stream));
Reject(() => PyRuntimeBases.Validate(root));
Reject(() => root.Invoke([], [], []));
var fake = new PyClass("TextIOWrapper");
PyOps.FinalizeOrdinaryClass(fake);
Same(fake, PyRuntimeBases.ForDeclaration(fake));
new PyInstance(fake);
var mid = Child("Journal", root);
var leaf = Child("Report", mid);
var chain = (PyTuple)PyObject.GetAttr(root, "__mro__")!;
if (chain.Length != 4) throw new Exception();
Same(root, chain.Items[0]);
Same(PyType.Get("object"), chain.Items[3]);
Same(root, PyObject.GetAttr(mid, "__base__"));
Same(mid, PyObject.GetAttr(leaf, "__base__"));
var mro = (PyTuple)PyObject.GetAttr(leaf, "__mro__")!;
Same(mro, PyObject.GetAttr(leaf, "__mro__"));
Same(leaf, mro.Items[0]);
Same(mid, mro.Items[1]);
for (int i = 0; i < chain.Length; ++i) Same(chain.Items[i], mro.Items[i + 2]);
Reject(() => new PySuper(leaf, leaf));
var alloc = PyObject.GetAttr(PyType.Get("object"), "__new__");
foreach (var cls in new[] { mid, leaf })
{
    Reject(() => cls.Invoke([stream], [], []));
    Reject(() => new PyInstance(cls));
    Reject(() => PyOps.CallValue(alloc, [cls], [], []));
    Reject(() => cls.SetAttr("__del__", null));
    Reject(() => cls.DeleteAttr("__new__"));
}
foreach (object cls in new object[] { root, mid, leaf })
{
    foreach (string name in new[] { "__new__", "__init__", "__del__", "__dict__", "write", "flush", "close", "detach" })
        Reject(() => PyOps.CallValue(PyObject.GetAttr(cls, name), [stream], [], []));
    Reject(() => PyOps.PrepareOrdinaryMiClass("Mixed", [cls, fake]));
    Reject(() => PyOps.PrepareOrdinaryMiClass("Mixed", [fake, cls]));
}
if (capture.ToString() != "") throw new Exception();
Console.WriteLine("declaration controls OK");

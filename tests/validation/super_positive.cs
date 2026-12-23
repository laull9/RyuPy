using System;
using RyuPy.Runtime;
// 直接 ABI 的有效和失效轨迹；原样 Python 样例独立对照 CPython。
var root = new PyClass("Root"); var c = (PyClass)PyOps.MakeClass("Child", [root], null);
PyFunction Fn(string name, PyCall body) => new(name, PySignature.Create(name, [], [], []), body, [], false);
root.SetAttr("read", Fn("read", (_, args, _, _) => args[0]));
var a = new PyInstance(c); var b = new PyInstance(c);
var x = new PySuper(c, a); var y = new PySuper(c, b);
for (int i = 0; i < 3; i++)
    if (!ReferenceEquals(a, PyPic.CallMethod0(113, x, "read")) || !ReferenceEquals(b, PyPic.CallMethod0(113, y, "read"))) return 1;
root.SetAttr("read", Fn("replacement", (_, _, _, _) => 42L));
if (!Equals(42L, PyPic.CallMethod0(113, x, "read")) || !root.DeleteAttr("read")) return 2;
try { PyPic.CallMethod0(113, y, "read"); return 3; } catch (PyAttributeError) { }
Console.WriteLine("super-ok");
return 0;

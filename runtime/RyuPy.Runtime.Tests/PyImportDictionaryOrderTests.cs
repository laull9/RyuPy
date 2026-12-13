// 原生源码模块真实导入链；检查公开属性而不是仅检查内部 State 存储。
using System;
using System.Linq;
using RyuPy.Runtime;
using Xunit;
namespace RyuPy.Runtime.Tests;
[Collection("生成器帧栈")]
public class PyImportDictionaryOrderTests
{
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void InitializingFailedAndRetriedModulesExposeOneOrderedDictionary(bool package)
    {
        string name = "sequence_" + Guid.NewGuid().ToString("N");
        string file = package ? "/virtual/pkg/__init__.py" : "/virtual/mod.py";
        string[] prefix = package
            ? ["__name__", "__doc__", "__package__", "__loader__", "__spec__", "__path__", "__file__", "__cached__", "__builtins__"]
            : ["__name__", "__doc__", "__package__", "__loader__", "__spec__", "__file__", "__cached__", "__builtins__"];
        int calls = 0;
        PyDict? old = null;
        PyDict? active = null;
        static string[] Keys(PyDict dict) =>
            Assert.IsType<PyList>(PyOps.CallBuiltin("list", [dict], [], [])).Items.Cast<string>().ToArray();
        PyModules.RegisterInstanceSourceLocated(name, package ? name : "", file, 1, file, package, state =>
        {
            calls++;
            var partial = PyModules.Import(name);
            var dict = Assert.IsType<PyDict>(PyObject.GetAttr(partial, "__dict__"));
            active = dict;
            Assert.Equal(prefix, Keys(dict));
            var callee = PyModuleInstances.LoadName(state, "globals");
            Assert.Same(dict, PyModuleInstances.CallDirectGlobals(state, callee));
            PyModuleInstances.StoreName(state, "first", 1L);
            PyModuleInstances.StoreName(state, "second", 2L);
            partial.SetAttr("first", 3L);
            Assert.Equal(prefix.Concat(["first", "second"]), Keys(dict));
            if (calls == 1) { old = dict; throw new PyValueError("first failure"); }
            PyObject.DelAttr(partial, "first");
            dict.Set("first", 4L);
            Assert.Equal(4L, partial.GetAttr("first"));
        });
        Assert.Throws<PyValueError>(() => PyModules.Import(name));
        var complete = PyModules.Import(name);
        Assert.Equal(2, calls);
        Assert.Same(complete, PyModules.Import(name));
        Assert.Same(active, PyObject.GetAttr(complete, "__dict__"));
        Assert.NotSame(old, active);
        Assert.Equal(prefix.Concat(["second", "first"]), Keys(active!));
        Assert.Equal(prefix.Concat(["first", "second"]), Keys(old!));
        Assert.Equal(3L, old!.Get("first"));
    }
}

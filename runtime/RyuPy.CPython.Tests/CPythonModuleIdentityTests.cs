// provider 拥有真实类型和描述符，不将原生 module 类型按内建名字送进外来解释器。
using RyuPy.Runtime;

namespace RyuPy.CPython.Tests;

public partial class CPythonClassBridgeTests
{
    [Fact]
    public void ForeignModuleRetainsInterpreterClassAndNeverReceivesNativeRoot()
    {
        RequireHost();
        PyModule helper = Bootstrap.Host.Import("bridge_fixture.live_module_dict");
        var module = Assert.IsType<PyModule>(SuperCall(helper.GetAttr("namespace_fixture")));
        object root = PyObject.TypeOf(module);
        Assert.IsAssignableFrom<IPyForeignObject>(root);
        Assert.NotSame(PyType.Get("module"), root);
        Assert.Same(root, module.GetAttr("__class__"));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [module, root], [], []));
        Assert.Equal(true, PyOps.CallBuiltin("isinstance", [module, PyType.Get("module")], [], []));
        Assert.Equal(false, PyOps.CallBuiltin("isinstance", [1L, root], [], []));
        module.SetAttr("__class__", root);
        Assert.Same(root, PyObject.TypeOf(module));
        Assert.Same(root, module.GetAttr("__class__"));
    }
}

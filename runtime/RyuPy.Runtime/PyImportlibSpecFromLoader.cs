// 只构造非文件规格：不查询 finder，不发布模块，也不调用 create_module/exec_module。
namespace RyuPy.Runtime;

internal static class PyImportlibSpecFromLoader
{
    internal static readonly PyFunction Function = Build();

    private static PyFunction Build()
    {
        var signature = PySignature.Create("spec_from_loader", ["name", "loader", "origin", "is_package"],
            ["pos", "pos", "kwonly", "kwonly"], ["0", "0", "1", "1"]);
        var function = new PyFunction("spec_from_loader", signature, Invoke,
            [null, null, PyNone.Instance, PyNone.Instance], false);
        function.CaptureModule("_frozen_importlib");
        return function;
    }

    private static object? Invoke(PyFunction self, object?[] args, string[] names, object?[] values)
    {
        // 通用绑定器在超量位置参数时先报数量。仅在这条错误路径提前完成关键字检查；
        // 有问题的关键字优先于位置数量，且两者都在读取 loader 前完成。
        if (args.Length > 2 && names.Length != 0)
        {
            _ = PyBinder.Bind(self.Signature, args[..2], names, values, self.Defaults);
            string count = names.Length == 1 ? "1 keyword-only argument" : $"{names.Length} keyword-only arguments";
            throw (PyBaseException)PyErrors.PrepareRaise(new PyTypeError("spec_from_loader() takes 2 positional arguments "
                + $"but {args.Length} positional arguments (and {count}) were given"));
        }
        object?[] bound = PyBinder.Bind(self.Signature, args, names, values, self.Defaults);
        object? name = bound[0], loader = bound[1], origin = bound[2], package = bound[3];
        if (origin is null or PyNone) TryRead(loader, "_ORIGIN", out origin);
        // 显式假值不回读 _ORIGIN，但仍参加文件协议探测；真值直接短路。
        if (!PyOps.Truthy(origin) && TryRead(loader, "get_filename", out _))
            throw (PyBaseException)PyErrors.PrepareRaise(new PyNotImplementedError(
                "spec_from_loader(): file-location loaders are not implemented"));
        if (package is null or PyNone) package = IsPackage(loader, name);
        return PyOps.CallValue(PyModuleSpec.Type, [name, loader], ["origin", "is_package"], [origin, package]);
    }

    private static object? IsPackage(object? loader, object? name)
    {
        // hasattr 和实际读取是两次可观察的绑定。只有第二次读取及其调用吞 ImportError；
        // 返回值的真值协议由 ModuleSpec 自身调用，不属于这里的异常处理区域。
        if (!TryRead(loader, "is_package", out _)) return false;
        try
        {
            object? method = PyObject.GetAttr(loader, "is_package");
            return PyOps.CallValue(method, [name], [], []);
        }
        catch (PyBaseException error) when (PyExceptionMatch.Match(error, PyType.Get("ImportError")))
        {
            return PyNone.Instance;
        }
    }

    private static bool TryRead(object? loader, string field, out object? value)
    {
        try
        {
            value = PyObject.GetAttr(loader, field);
            return true;
        }
        catch (PyBaseException error) when (PyExceptionMatch.Match(error, PyType.Get("AttributeError")))
        {
            value = PyNone.Instance;
            return false;
        }
    }
}

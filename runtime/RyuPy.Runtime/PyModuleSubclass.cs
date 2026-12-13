// 独立创建的、原生 module 布局的单根直接子类；不承诺一般元类或 loader 接管。
// 不创设 PyInstance 替身。只复用真实的模块实例字典以及已有 module.__init__。
#if NATIVE_MODULE_SUBCLASS
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    internal bool HasModuleLayout;
    private bool _moduleReady;
    private PyTuple? _moduleBases;
    private PyTuple? _moduleMro;
    internal PyTuple ModuleBases => _moduleBases ??= new PyTuple([PyModuleIdentity.Root]);
    internal PyTuple ModuleMro => _moduleMro ??= new PyTuple([this, PyModuleIdentity.Root, PyBaseObject.Type]);

    internal void FinalizeModuleLayout()
    {
        if (BaseClass is not null || HasMultipleInheritance || HasForeignHierarchy || BuiltinBase is not null
            || ExceptionFactory is not null || HasStringLayout || HasListLayout || HasDictLayout || HasEnumMetadata
            || DataclassActive || !IsNativeRuntimeClass || PyProvider.Current is not null)
            throw UnsupportedModuleLayout();
        foreach (var field in Attributes) CheckModuleMember(field.Key, field.Value);
        _moduleReady = true;
    }

    internal void RequireModuleLayout()
    {
        if (!_moduleReady || PyProvider.Current is not null) throw UnsupportedModuleLayout();
    }

    internal static void CheckModuleMember(string name, object? value)
    {
        // 未安装的特殊协议不能当作普通字段默默接受。类完成后增删也走同一校验。
        bool protocol = name.StartsWith("__", StringComparison.Ordinal)
            && name.EndsWith("__", StringComparison.Ordinal);
        if (protocol && name is not ("__module__" or "__qualname__" or "__doc__" or "__annotations__"
                or "__init__" or "__getattr__")
            || name is "__init__" or "__getattr__" && value is not PyFunction
            || value is PyProperty or PyCachedProperty or PyInstance or IPyForeignObject)
            throw UnsupportedModuleLayout();
    }
    private static PyNotImplementedError UnsupportedModuleLayout() =>
        new("module subclass requires a direct native base and supported plain attributes");
}

internal static partial class PyModuleConstructor
{
    private static readonly ConditionalWeakTable<PyModule, PyClass> Subtypes = new();
    internal static object ActualType(PyModule module) => Subtypes.TryGetValue(module, out var type)
        ? type : PyModuleIdentity.Root;

    internal static PyModule CreateSubclass(PyClass type, object?[] args, string[] names, object?[] values)
    {
        type.RequireModuleLayout();
        var module = PyModuleInstances.CreateRawModule();
        var dict = (PyDict)module.GetAttr("__dict__")!;
        Created.Add(module, dict);
        Subtypes.Add(module, type);
        if (type.Attributes.TryGetValue("__init__", out var init))
        {
            object? result = PyObject.InvokeBound(init, type, module, args, names, values);
            if (result is not (null or PyNone))
                throw Error($"__init__() should return None, not '{PyRepr.TypeName(result)}'");
        }
        else new Initializer(module).Invoke(args, names, values);
        return module;
    }

    internal static object BaseMethod(PyModule instance, string name) => name switch
    {
        "__init__" => new Initializer(instance),
        _ => throw new PyAttributeError($"'super' object has no attribute '{name}'"),
    };
}
#endif

// 真实模块帧上的私有类体事务。显式元类、基值都在语句处捕获，不依赖字符串注册表。
#if NATIVE_TYPE_FACTORY
using System;

namespace RyuPy.Runtime;

public static partial class PyLexicalClassFactory
{
    private sealed class OwnedFrame(string name, ModuleExecutionSource origin, PyTuple bases, object meta, PyDict fields)
        : Frame(name, null, null, name, prepared: new(StringComparer.Ordinal))
    {
        internal readonly ModuleExecutionSource Origin = origin;
        internal readonly PyTuple Declared = bases;
        internal readonly object Meta = meta;
        internal readonly PyDict Fields = fields;
    }

    /// <summary>仅静态文件模块的签发语句；不接收用户可传递的代码 token。</summary>
    public static object PrepareOwned(string name, object?[] bases, object?[] explicitMeta, long site)
    {
        var caller = PyTraceback.CallerSource(1);
        if (site < 0 || caller.Origin is not ModuleExecutionSource origin || !ReferenceEquals(PyClass.FactoryCaller(), origin.Source)
            || string.IsNullOrEmpty(name) || bases.Length > 1 || explicitMeta.Length is not (0 or 2))
            throw Unsupported("owned class source");
        var declared = new PyTuple((object?[])bases.Clone());
        var meta = PyClass.SelectFactory(declared, explicitMeta);
        if (!caller.TryReadName(out var module) || module is not string)
            throw Unsupported("owned class globals");
        var fields = new PyDict();
        fields.Set("__module__", module);
        fields.Set("__qualname__", name);
        return new OwnedFrame(name, origin, declared, meta, fields);
    }

    private sealed class TypeCall(object root, CompiledCodeSource code) : IPyNativeCallable
    {
        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            if (!ReferenceEquals(PyClass.FactoryCaller(), code))
                throw Unsupported("type call owner");
            if (args.Length == 0) throw new PyTypeError("descriptor '__call__' of 'type' object needs an argument");
            return PyClass.InvokeTypeCall(root, args[0], args[1..], names, values);
        }
    }

    /// <summary>仅精确内建根，先于实参捕获。不开放整个 type 属性面。</summary>
    public static object CaptureOwnedTypeCall(object root, long site)
    {
        if (site < 0 || !ReferenceEquals(root, PyType.Get("type"))) throw Unsupported("type call root");
        return new TypeCall(root, PyClass.FactoryCaller());
    }
}
#endif

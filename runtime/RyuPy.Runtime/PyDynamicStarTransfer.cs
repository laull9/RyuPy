// 普通原生实例的 IMPORT_STAR 冷路合同；显式普通端点试点可另接真实 import；不执行包 fromlist 或外部协议。
using System;
using System.Linq;

namespace RyuPy.Runtime;

internal sealed class PyDynamicStarTransfer
{
    private readonly PyCompiledModuleCode destination, source;

    // 登记时捕获两端真实代码，而不是在执行时根据可变模块属性或同名缓存推测能力。
    internal PyDynamicStarTransfer(string owner, string from)
    {
        if (owner == from || !Plain(owner) || !Plain(from) || PyProvider.Current is not null
            || PyModules.TryCached(owner, out _) || PyModules.TryCached(from, out _))
            throw Refuse("expected two distinct cold ordinary modules");
        destination = PyModules.StarCode(owner, "", false);
        source = PyModules.StarCode(from, "", false);
    }

    internal PyCompiledModuleCode Owner => destination;

    // 验证身份必须早于执行源模块正文；缓存命中不是用同名对象补足代码证据。
    internal void Import(object context, string from)
    {
        if (context is not PyModuleExecutionContext executing
            || !ReferenceEquals(executing.Builtins, PyModuleBuiltins.Default)
            || source.Name != from || !ReferenceEquals(source, PyModules.StarCode(from, "", false)))
            throw Refuse("unregistered source or context");
        _ = State(destination, executing.State, null);
        PyModuleInstances.ImportGuard(context);
        if (PyModules.TryCached(from, out var warm)) _ = State(source, null, warm);
        var loaded = PyModules.Import(from);
        Apply(context, loaded);
    }

    private static bool Plain(string name) => name.Length != 0 && name != "__main__" && !name.Contains('.');

    // 单独的值传输阶段，调用方须先完成正常 import。不得自行加载另一对象或绕过失败缓存。
    internal void Apply(object context, PyModule loaded)
    {
        if (context is not PyModuleExecutionContext executing
            || !ReferenceEquals(executing.Builtins, PyModuleBuiltins.Default))
            throw Refuse("expected native execution context");
        var dst = State(destination, executing.State, null);
        var src = State(source, null, loaded);
        CheckKeys(dst);
        CheckKeys(src);
        CheckProtocol(dst, destination);
        CheckProtocol(src, source);
        bool explicitNames = src.TryGet("__all__", out object? all);
        if (!explicitNames)
        {
            // CPython 的隐式名单是有序键快照；整数等非法键本身不提前报错，保留已复制的前缀。
            foreach (object? name in src.Keys.ToArray())
                Publish(name, explicitNames: false);
            return;
        }
        if (all is PyList list)
        {
            for (int n = 0; n < list.Count; n++) Publish(list.GetItem((long)n), true);
        }
        else if (all is PyTuple tuple && tuple.GetType() == typeof(PyTuple))
        {
            foreach (var name in tuple.Items) Publish(name, true);
        }
        else if (all is string text)
        {
            // str 本身是导出名序列；按 Python 码点扫描而非逐 UTF-16 单元或每次重扫前缀。
            for (int offset = 0; offset < text.Length;) Publish(PyText.ReadAt(text, ref offset), true);
        }
        // 三种精确序列的任意非空首元素都是 int，绝不需要计算可能溢出的 range 长度。
        else if (all is PyBytes bytes) { if (bytes.Count != 0) Publish(bytes.GetItem(0), true); }
        else if (all is PyByteArray buf) { if (buf.Count != 0) Publish(buf.GetItem(0), true); }
        else if (all is PyRange range) { if (!range.IsEmpty) Publish(range.Start, true); }
        // IMPORT_STAR 消费序列索引，不等价于一般订阅；精确 dict 的 mapping slot 不得运行。
        else if (all is PyDict) throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError("dict is not a sequence"));
        else if (all is null or PyNone or bool or int or long or System.Numerics.BigInteger or double or float or PySet or PyFrozenSet)
            throw (PyTypeError)PyErrors.PrepareRaise(new PyTypeError($"'{PyRepr.TypeName(all)}' object does not support indexing"));
        else if (all is PyInstance instance && instance.GetType() == typeof(PyInstance)
            && instance.ForeignInstance is null && !instance.Class.HasForeignHierarchy)
        {
            for (long index = 0; ; index++)
            {
                // 每次重新读 __getitem__；拒绝不同布局/外来描述符，不让 __iter__ 或 __len__ 代替索引。
                if (!instance.Class.TryLookup("__getitem__", out _, out var getter) || getter is not PyFunction)
                    throw Refuse("unsupported export sequence");
                long srcVersion = src.Version, dstVersion = dst.Version;
                object? name;
                try { name = PyOps.GetItem(instance, index); }
                catch (PyBaseException error) when (PyExceptionMatch.Match(error, PyType.Get("IndexError"))) { return; }
                // 用户索引可重入、修改字典或撤销登记；不得据原名字改写替身模块。
                _ = State(source, null, loaded);
                _ = State(destination, executing.State, null);
                if (src.Version != srcVersion) CheckKeys(src);
                if (dst.Version != dstVersion) CheckKeys(dst);
                CheckProtocol(src, source);
                CheckProtocol(dst, destination);
                Publish(name, true);
            }
        }
        else throw Refuse("expected a native export sequence");

        void Publish(object? name, bool explicitNames)
        {
            if (name is PyStringInstance or IPyForeignObject
                || name is PyInstance { ForeignInstance: not null })
                throw Refuse("non-exact string or foreign export name");
            if (name is not string key)
            {
                string which = explicitNames ? "Item" : "Key";
                string attr = explicitNames ? "__all__" : "__dict__";
                throw (PyTypeError)PyErrors.PrepareRaise(
                    new PyTypeError($"{which} in {source.Name}.{attr} must be str, not {PyRepr.TypeName(name)}"));
            }
            if (!explicitNames && key.StartsWith('_')) return;
            // 不能先验证整个名单；缺键或拒绝不回滚已完成的目标写入。
            var value = loaded.GetAttr(key);
            if (!dst.TryGet(key, out var prior) || PyModuleInstances.DynamicStarNeedsWrite(prior, value))
                dst.Set(key, value);
        }
    }

    private static PyDict State(PyCompiledModuleCode expected, PyModuleInstanceState? active, PyModule? loaded)
        => PyModuleInstances.DynamicStarState(expected, active, loaded);

    private static void CheckKeys(PyDict dict)
    {
        // 非普通键可能在随后字符串查找时执行自定义相等性。精确整数保留为隐式名单的迟到错误。
        foreach (var key in dict.Keys)
            if (key is not (string or int or long)) throw Refuse("unsupported namespace key protocol");
    }

    private static void CheckProtocol(PyDict dict, PyCompiledModuleCode code)
    {
        if (!dict.TryGet("__name__", out var name) || name is not string actual || actual != code.Name
            || dict.TryGet("__path__", out _) || dict.TryGet("__getattr__", out _))
            throw Refuse("customized module attributes");
    }

    internal static PyNotImplementedError Refuse(string why) => new("dynamic star candidate: " + why);
}

public static partial class PyModuleInstances
{
    internal static bool DynamicStarNeedsWrite(object? old, object? value) => NeedsStarWrite(old, value);

    internal static PyDict DynamicStarState(PyCompiledModuleCode expected, PyModuleInstanceState? active, PyModule? loaded)
    {
        if (PyProvider.Current is not null
            || !ReferenceEquals(expected, PyModules.StarCode(expected.Name, "", false))
            || !PyModules.TryCached(expected.Name, out var module) || module.State != (active is null ? 2 : 1)
            || (loaded is not null && !ReferenceEquals(module, loaded)) || module.ForeignObject is not null
            || !States.TryGetValue(module, out var state) || !ReferenceEquals(state.Code, expected)
            || (active is not null && !ReferenceEquals(state, active)) || state.NativeGlobals is not { } dict)
            throw PyDynamicStarTransfer.Refuse("wrong registered instance or initialization phase");
        return dict;
    }
}

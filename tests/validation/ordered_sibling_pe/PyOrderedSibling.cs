// 私有原语：只在运行中的原生实例接收兄弟普通文件的真实发布；不改旧槽或编译准入。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    // State.Code 是目标的初始代码，不一定是本次 Execute(code, target) 的代码。
    // 只在模块正文期间可用；导入嵌套时恢复外层，失败后不留下已退出的借用。
    [ThreadStatic] private static PyModuleExecutionContext? runningNative;
    private static void ExecuteNative(PyCompiledModuleCode code, PyModuleExecutionContext context)
    {
        var previous = runningNative;
        runningNative = ReferenceEquals(code, context.State.Code) ? context : null;
        try { code.Execute(context); }
        finally { runningNative = previous; }
    }

    /// <summary>仅隔离试验：使用当前实例执行有序同包导入。</summary>
    public static void ImportOrderedSibling(object raw, string member)
    {
        var cursor = new OrderedSibling(raw, member);
        while (cursor.PublishNext()) { }
    }

    // 仅内部可见：测试可在两次发布之间检查真实目标及下一次活读，产品不注入回调。
    internal sealed class OrderedSibling
    {
        private readonly PyModuleExecutionContext caller;
        private readonly PyCompiledModuleCode code;
        private readonly PyModule source;
        private readonly PyDict origin, destination;
        private readonly PyList? list;
        private readonly object?[]? tuple;
        private readonly List<string>? keys;
        private long originVersion, destinationVersion;
        private int index;
        private bool stopped;

        private static PyNotImplementedError Denied() => new("ordered sibling requires a plain native instance import");

        private static PyDict Plain(PyDict fields)
        {
            // 非字符串键的比较可能调用用户代码；先遍历真实键，不先查同哈希项。
            foreach (object? key in fields.Keys)
                if (key is not string) throw Denied();
            return fields;
        }

        private static PyModuleInstanceState Owner(PyCompiledModuleCode code, int phase)
        {
            if (PyProvider.Current is not null || code.StockEntry || code.StockModule
                || !PyModules.TryCached(code.Name, out var owner) || owner.State != phase
                || owner.ForeignObject is not null || owner.Name != code.Name
                || !States.TryGetValue(owner, out var state) || state.NativeGlobals is null
                || !ReferenceEquals(state.Code, code)
                || !ReferenceEquals(PyModules.RegisteredInstanceCode(code.Name), code))
                throw Denied();
            return state;
        }

        private void RequireCaller()
        {
            if (!ReferenceEquals(caller, runningNative) || caller.State.Code is not { } target
                || !ReferenceEquals(Owner(target, 1), caller.State)) throw Denied();
        }

        internal OrderedSibling(object raw, string member)
        {
            caller = Context(raw);
            RequireCaller();
            destination = Plain(caller.State.NativeGlobals!);
            if (caller.Builtins is not PyDict builtins || member.Length == 0 || member.Contains('.'))
                throw Denied();
            Plain(builtins);
            ImportGuard(caller);
            string package = RelativePackage(caller.State);
            if (package.Length == 0 || package != caller.State.Code!.Package) throw Denied();
            // 不允许同名替换父包或借 legacy 路径 getter 纳入未证明的实例域。
            if (!PyModules.TryCached(package, out var parent) || parent.State is not (1 or 2)
                || PyModules.RegisteredInstanceCode(package) is not { IsPackage: true } parentCode
                || Plain(Owner(parentCode, parent.State).NativeGlobals!).TryGet("__getattr__", out _))
                throw Denied();
            string name = package + "." + member;
            code = PyModules.RegisteredInstanceCode(name);
            if (code.Name != name || code.Package != package || code.StockEntry || code.StockModule
                || code.IsPackage || name == caller.State.Code.Name) throw Denied();

            // 普通文件没有包 fromlist 子模块试探；不得把 * 交给按成员查子模块的循环。
            source = PyModules.ImportOrderedLeaf(name);
            RequireCaller();
            _ = Owner(parentCode, parent.State);
            Plain(destination);
            origin = Plain(Owner(code, 2).NativeGlobals!);
            destinationVersion = destination.Version;
            originVersion = origin.Version;
            RequirePlainSource();
            if (origin.TryGet("__all__", out object? exports))
            {
                if (exports is PyList items) list = items;
                else if (exports is PyTuple sequence && sequence.GetType() == typeof(PyTuple))
                    tuple = sequence.Items;
                else throw Denied();
            }
            else
            {
                // 隐式只拍摄当时的真实键序，绝不拍摄值；覆盖不移位，删除重插排到末尾。
                keys = [];
                foreach (object? key in origin.Keys)
                    if (key is string text && !text.StartsWith('_')) keys.Add(text);
            }
        }

        private void RequirePlainSource()
        {
            if (!PyModules.TryCached(code.Name, out var current) || !ReferenceEquals(current, source)
                || !ReferenceEquals(Owner(code, 2).NativeGlobals, origin)
                || origin.TryGet("__path__", out _) || origin.TryGet("__getattr__", out _)
                || origin.TryGet("__class__", out _) || !origin.TryGet("__name__", out var actual)
                || actual is not string name || name != code.Name)
                throw Denied();
        }

        internal bool PublishNext()
        {
            if (stopped) return false;
            stopped = true; // 出错时保已写前缀，不允许继续遗漏后的项。
            RequireCaller();
            if (origin.Version != originVersion) originVersion = Plain(origin).Version;
            if (destination.Version != destinationVersion) destinationVersion = Plain(destination).Version;
            RequirePlainSource();
            if (index >= (keys?.Count ?? list?.Count ?? tuple!.Length)) return false;
            object? item = keys is not null ? keys[index] : list is not null ? list.GetItem(index) : tuple![index];
            if (item is long)
                throw new PyTypeError($"Item in {code.Name}.__all__ must be str, not int");
            if (item is not string key || key.StartsWith("__", StringComparison.Ordinal))
                throw Denied(); // 不冒领模块类型方法、描述符或外来序列协议。
            object? value;
            try { value = source.GetAttr(key); }
            catch (PyAttributeError error)
            {
                error.UserAttributes["name"] = key;
                error.UserAttributes["obj"] = source;
                throw;
            }
            StoreName(caller, key, value);
            destinationVersion = destination.Version;
            index++;
            stopped = false;
            return true;
        }
    }
}

public static partial class PyModules
{
    internal static PyModule ImportOrderedLeaf(string name)
    {
        _ = SourceDiscoveryRegistration(name);
        return ImportDiscoveryParent(name);
    }
}

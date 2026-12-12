// 受限源码叶子的 IMPORT_STAR：只使用原 Legacy 槽，拒绝非同一编译域、动态形状与初始化中的来源。
using System;
namespace RyuPy.Runtime;

public static partial class PyModules
{
    /// <summary>只接编译期认证的普通模块；绝不把星号导入降成可尝试子模块的 ImportAttr。</summary>
    public static void ImportStar(string owner, string module, string package, bool explicitNames, object[] names)
    {
        if (!Cache.TryGetValue(owner, out PyModule? target) || target.State != 1
            || !LegacySource(target, owner) || PyProvider.Current is not null)
            throw UnsupportedStar("target is not a running legacy module");
        if (package.Length != 0 && (!ReadStar(target, "__package__", out object? current)
            || current is not string original || original != package))
            throw UnsupportedStar("relative package changed");
        PyModule source = Import(module);
        if (!LegacySource(source, module) || source.State != 2 || ReferenceEquals(source, target)
            || ReadStar(source, "__path__", out _) || ReadStar(source, "__getattr__", out _))
            throw UnsupportedStar("expected a fully initialized plain source module");
        bool hasAll = ReadStar(source, "__all__", out object? exports);
        if (explicitNames != hasAll) throw UnsupportedStar("__all__ presence changed");
        if (hasAll)
        {
            // 普通 list/tuple 逐项校验，保留重复项和私名；只读快照不信任发生过修改的静态字面量。
            if (exports is PyList list && list.Count == names.Length)
            {
                for (int i = 0; i < names.Length; i++)
                    CheckStarName(list.GetItem(i), names[i]);
            }
            else if (exports is PyTuple tuple && tuple.GetType() == typeof(PyTuple) && tuple.Length == names.Length)
            {
                for (int i = 0; i < names.Length; i++)
                    CheckStarName(tuple.Items[i], names[i]);
            }
            else throw UnsupportedStar("__all__ shape changed");
        }
        else
        {
            foreach (string key in source.DynamicAttributes.Keys)
                if (!key.StartsWith('_')) throw UnsupportedStar("additional dynamic public attribute");
            // 没有 __getattr__ 的普通槽才可先确认整个隐式键集，避免缺失槽被误报为显式缺项。
            // 每个 getter 只读一次；不能证明形状时，在发布任何目标值前拒绝。
            var values = new object?[names.Length];
            for (int i = 0; i < names.Length; i++)
                if (!ReadStar(source, (string)names[i], out values[i]))
                    throw UnsupportedStar("unbound implicit public slot");
            for (int i = 0; i < names.Length; i++) target.SetAttr((string)names[i], values[i]);
            return;
        }
        // 显式 __all__ 逐项活读后写真实槽。缺失属性原样抛出，先前的绑定不回滚。
        foreach (string name in names) target.SetAttr(name, source.GetAttr(name));
    }

    private static bool LegacySource(PyModule module, string name) =>
        module.Name == name && module.ForeignObject is null && !module.IsNativeRegistration &&
        !PyModuleInstances.IsInstance(module) && Registry.TryGetValue(name, out var registration) &&
        registration.MetadataEnabled && registration.InstanceCode is null &&
        Cache.TryGetValue(name, out var cached) && ReferenceEquals(module, cached);

    private static bool ReadStar(PyModule module, string key, out object? result)
    {
        try { result = module.GetAttr(key); return true; }
        catch (PyAttributeError) { result = null; return false; }
    }

    private static void CheckStarName(object? item, object expected)
    {
        if (item is not string name || expected is not string original || name != original)
            throw UnsupportedStar("__all__ item changed");
    }

    private static PyNotImplementedError UnsupportedStar(string reason) =>
        new($"legacy star import: {reason}");
}

// 包初始化中的字面量成员测试。不构造 globals() 的替身，不读取同名内建或导入子模块。
namespace RyuPy.Runtime;

public static partial class PyModules
{
    /// <summary>仅在已认证的包执行帧测试真正的绑定；negated 表示 not in。</summary>
    public static bool PackageKeyGuard(string owner, string key, bool negated)
    {
        if (key.Length == 0 || !char.IsAsciiLetter(key[0]) || PyProvider.Current is not null
            || !Cache.TryGetValue(owner, out var package) || package.State != 1
            || !LegacySource(package, owner) || Registry[owner].ResourceLocation?.IsPackage != true)
            throw new PyNotImplementedError("expected an initializing legacy source package");
        foreach (char c in key)
            if (c != '_' && !char.IsAsciiLetterOrDigit(c))
                throw new PyNotImplementedError("unsupported package key");

        // 即使 HIR 没有静态同名绑定，已初始化的子模块也可能向父包注入同名值。
        // 只在此刻实际命中的默认内建仍是规范函数时才可消去调用。
        if (ReadStar(package, "globals", out _) || ReadStar(package, "__builtins__", out _)
            || !PyModuleBuiltins.Default.TryGet("globals", out var builtin)
            || !ReferenceEquals(builtin, PyInstanceGlobals.Function))
            throw new PyNotImplementedError("package globals binding changed");

        // 普通源码 getter 对 typed 槽检查绑定位，动态槽检查未绑定哨兵；None/False/0 都是绑定。
        return ReadStar(package, key, out _) != negated;
    }
}

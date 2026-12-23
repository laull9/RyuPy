// 已认证类父边的冷读取；包只中转实际公开对象，不为类或函数签发凭据。
namespace RyuPy.Runtime;
public static partial class PyModules
{
    /// <summary>只允许已完成、原位置未变的真实普通包。拒绝时不查子模块，也不运行缺项钩子。</summary>
    public static object? ReadLinkedPackageMember(string expected, string member)
    {
        PyModule package = Import(expected);
        if (PyProvider.Current is not null || package.State != 2 || !LegacySource(package, expected)
            || !Registry.TryGetValue(expected, out var registration)
            || !ResourceLocations.TryGetValue(package, out var location)
            || location is not { IsPackage: true, Kind: 2 }
            || !ReferenceEquals(registration.ResourceLocation, location)
            || package.Metadata is not { } metadata
            || member.Length == 0 || member.StartsWith("__", System.StringComparison.Ordinal) || member.Contains('.')
            || ReadStar(package, "__getattr__", out _)
            || !ReadStar(package, "__path__", out object? path) || !metadata.SearchPathUnchanged(path)
            || !LinkedPackageSpec(package, metadata, path, location.Anchor)
            || !ReadStar(package, member, out object? value))
            throw new PyNotImplementedError("linked class import requires an unchanged completed native package and an already bound plain member");
        return value;
    }

    // 不经 ModuleSpec 的用户可改属性读取器，尤其不调用 cached/origin 上的协议。
    private static bool LinkedPackageSpec(PyModule package, PyModuleMetadata metadata, object? path, string origin)
    {
        if (metadata.Spec is not { } spec || !PyModuleSpec.IsOriginal(spec)
            || !ReadStar(package, "__spec__", out var publicSpec) || !ReferenceEquals(publicSpec, spec)
            || !ReadStar(package, "__loader__", out var publicLoader) || publicLoader is not PyInstance loader
            || !ReferenceEquals(loader, metadata.Initial("__loader__"))) return false;
        PyCompiledModuleLoader.RequireOriginalProtocol(loader);
        return Read(spec, "name") is string name && name==package.Name
            && Read(spec, "origin") is string file && file==origin
            && ReferenceEquals(Read(spec, "loader"),loader)
            && ReferenceEquals(Read(spec, "submodule_search_locations"),path)
            && Read(spec, "_set_fileattr") is true
            && ReferenceEquals(Read(spec, "_cached"),metadata.Initial("__cached__"));
    }
    private static object? Read(PyInstance owner, string key) =>
        owner.Class.TryGetInstanceSlot(key,out int slot) && owner.TryGetSlot(slot,out var value) ? value : null;
}

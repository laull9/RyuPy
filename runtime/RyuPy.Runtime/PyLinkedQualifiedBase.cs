// 仅由已核准的模块属性父表达式调用，检查真正的接收者再读取一次实际公开属性。
namespace RyuPy.Runtime;
public static partial class PyModules
{
    /// <summary>验证真实当前普通模块并读取一次公开父类属性。</summary>
    public static object? CaptureLinkedQualifiedBase(object? receiver,string expected,string member)
    {
        if (receiver is not PyModule module || PyProvider.Current is not null
            || expected.Length==0 || expected.Contains('.') || member.Length==0 || member.StartsWith("__",System.StringComparison.Ordinal)
            || module.State is not (1 or 2) || !LegacySource(module,expected)
            || !Registry.TryGetValue(expected,out var registration) || registration.Package!=""
            || registration.ResourceLocation?.IsPackage==true
            || !module.MatchesLegacyRegistration(registration.Init,registration.Get,registration.Set)
            || ReadStar(module,"__getattr__",out _))
            throw new PyNotImplementedError("linked class qualified base requires the current plain native module receiver");
        return module.GetAttr(member);
    }
}

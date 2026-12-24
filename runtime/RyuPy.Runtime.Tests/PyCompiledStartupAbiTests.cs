// 编译产品启动的真实Runtime PE增量：旧公开初始化器保持；显式多组入口仅添加已核实的独立签名，无额外重载。
namespace RyuPy.Runtime.Tests;

public partial class PyTraceStateArtifactTests
{
    [Fact]
    public void CompiledStartupAddsOnlyTheDeclaredInitializerAndPreservesLegacyAbi()
    {
        var actual = PublicAbi(typeof(PySystem).Assembly.Location)
            .Where(item => item.StartsWith("M:RyuPy.Runtime.PySystem:Initialize", StringComparison.Ordinal))
            .Order(StringComparer.Ordinal).ToArray();
        Assert.Equal(new[] {
            "M:RyuPy.Runtime.PySystem:Initialize:150:[0;0;2](String,String[])->Void:",
            "M:RyuPy.Runtime.PySystem:InitializeClosedNativeCore:150:[0;0;2](String,String[])->Void:",
            "M:RyuPy.Runtime.PySystem:InitializeClosedNativeCorePlan:150:[0;0;2](String,String[])->Void:",
            "M:RyuPy.Runtime.PySystem:InitializeCompiledBase:150:[0;0;2](String,String[])->Void:"
        }, actual);

        var registrars = PublicAbi(typeof(PySystem).Assembly.Location)
            .Where(item => item.StartsWith("M:RyuPy.Runtime.PySystem:RegisterClosedNative", StringComparison.Ordinal)
                || item.StartsWith("M:RyuPy.Runtime.PySystem:FinishClosedNativeRegistration", StringComparison.Ordinal))
            .Order(StringComparer.Ordinal).ToArray();
        Assert.Equal(new[] {
            "M:RyuPy.Runtime.PySystem:FinishClosedNativeRegistration:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:FinishClosedNativeRegistrationPlan:150:[0;0;1](Int32)->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativeMath:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanCollections:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanContextTyping:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanDateTime:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanFunctools:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanFuture:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanMath:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanOs:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanRegexTextWrap:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanString:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanTypes:150:[0;0;0]()->Void:",
            "M:RyuPy.Runtime.PySystem:RegisterClosedNativePlanWarnings:150:[0;0;0]()->Void:"
        }, registrars);
    }
}

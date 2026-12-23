// 产品ABI专项保护稳定的手写签名集合；无关模块增加公开合同不会令旧模块计数测试误报。
namespace RyuPy.Runtime.Tests;

public partial class PyTraceStateArtifactTests
{
    // 当前产物增量，不改写历史 Trace V1 六项词法许可。
    private const string CompiledLexicalPrepare =
        "M:RyuPy.Runtime.PyLexicalClassFactory:PrepareLexical:150:[0;0;4](String,String,Object,Object[])->Object:";
    private const string CompiledNamedTuplePrepare =
        "M:RyuPy.Runtime.PyLexicalClassFactory:PrepareNamedTuple:150:[0;0;4](String,String,Object,Object)->Object:";

    [Fact]
    public void CompiledLexicalEntryPreservesTheOrdinaryAndProviderContracts()
    {
        var actual = PublicAbi(typeof(PyLexicalClassFactory).Assembly.Location)
            .Where(item => item.Contains(":RyuPy.Runtime.PyLexicalClassFactory:", StringComparison.Ordinal));
        var expected = LexicalClassFactoryPublicAdditions().Append(CompiledLexicalPrepare).Append(CompiledNamedTuplePrepare)
            .Append("M:RyuPy.Runtime.PyLexicalClassFactory:Begin:150:[0;0;3](String,String,Object[])->Object:")
            .Append("M:RyuPy.Runtime.PyLexicalClassFactory:Abort:150:[0;0;1](Object)->Void:");
        Assert.Equal(expected.Order(StringComparer.Ordinal), actual.Order(StringComparer.Ordinal));
    }

    private static void AssertPublishedAbiSignatures(string[] actual)
    {
        // 同名重复记录会使许可与签名查询产生歧义，始终拒绝；各专项继续验证自身精确全集。
        Assert.Equal(actual.Length, actual.Distinct(StringComparer.Ordinal).Count());
        string[] required = PyTraceStateV1ArtifactContract.PublicAdditions()
            .Concat(SourcePublicAdditions()).Concat(MetadataPublicAdditions())
            .Concat(BuiltinPublicAdditions()).Concat(XmlPublicAdditions())
            .Concat(DefaultSourcePublicAdditions()).Concat(LexicalClassFactoryPublicAdditions())
            .Concat(DirectGlobalsPublicAdditions()).Concat(OrdinaryMiPublicAdditions())
            .Concat(RuntimeDerivedPublicAdditions()).Concat(ResourceContextPublicAdditions())
            .Concat(NativeAbiPublicAdditions()).Concat(CompressionPublicAdditions())
            .Concat(BinaryCryptoPublicAdditions()).Concat(ProviderPublicAdditions()).Concat(GeneratorSumPublicAdditions())
            .Concat(ApplicationLayoutPublicAdditions()).Append(CompiledLexicalPrepare).Append(CompiledNamedTuplePrepare)
            .Append("M:RyuPy.Runtime.PyOps:PrepareSiblingClass:150:[0;0;3](String,Object[],String)->Object:").ToArray();
        Assert.Equal(required.Length, required.Distinct(StringComparer.Ordinal).Count());
        foreach (string signature in required) Assert.Contains(signature, actual);
    }
}

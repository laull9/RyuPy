// 私有试验：只给同一条已认证发布的最后一个读者一次暖兄弟隐式星号，不开放发现或任意导出。
using System;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    /// <summary>仅在试验归档中登记确证的暖来源。</summary>
    public static void BindWarmIssuer(string owner, string key) =>
        BindPublication(owner, key, namedFirst: true, warmIssuer: true);

    /// <summary>仅准许同一次初始化且已取得私键的读者活读。</summary>
    public static void ImportWarmIssuer(object context, string receiver, string name)
    {
        var reader = Context(context);
        if (!Reads.Active.TryGetValue(reader, out var c)) throw RefuseStar("no active reader");
        try
        {
            if (c.Edge is not { NamedFirst: true, WarmIssuer: true } e
                || receiver != e.Reader.Name || !c.Consumed || c.WarmTransferred || name != e.Source.Name
                || !Reads.Pending.TryGetValue(e.Reader, out var pending) || !ReferenceEquals(c, pending))
                throw RefuseStar("unexpected warm issuer site");
            // 先核真正执行的父、来源和读者三代，拒绝以公开属性或可变名字冒充授权。
            var token = PublishedValue(c, e);
            var dst = StarGlobals(e.Reader, reader.State);
            CheckReadContext(reader, e.Owner.Name);
            var src = StarGlobals(e.Source, null);
            if (!dst.TryGet(e.Key, out var alias) || !ReferenceEquals(token, alias)
                || !Reads.Issued.TryGetValue(src, out var proof) || !ReferenceEquals(proof, e)
                || ReferenceEquals(dst, src) || src.TryGet("__all__", out _)
                || !PyModules.TryCached(name, out var issuer))
                throw RefuseStar("expected same published implicit issuer");

            // 已完成来源的正常缓存命中，不发现新模块，不重挂已完成子模块。
            if (!ReferenceEquals(PyModules.Import(name), issuer)) throw RefuseStar("changed issuer");
            TransferStar(dst, issuer, src, stableOverlap: true);
            c.WarmTransferred = true;
        }
        catch { c.Failed = true; throw; }
    }
}

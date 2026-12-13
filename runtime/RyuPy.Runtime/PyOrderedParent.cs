// 只允许初始化中的直接读者在一次真实父加载内读取已经提交的单个键；没有导入回退。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    // 代码身份由 BindOrderedStarPlan 的相同登记给出。生成后不持有用户值或实例。
    private sealed record PublishedEdge(PyCompiledModuleCode Owner, PyCompiledModuleCode Source,
        PyCompiledModuleCode Reader, string Key);

    private static ConditionalWeakTable<PyCompiledModuleCode, PublishedEdge>? publishedEdges;
    private static class Reads
    {
        internal static readonly ConditionalWeakTable<PyCompiledModuleCode, OrderedCursor> Pending = new();
        internal static readonly ConditionalWeakTable<PyModuleExecutionContext, OrderedCursor> Active = new();
        internal static readonly ConditionalWeakTable<PyModuleInstanceState, PublishedEdge> Completed = new();
    }

    private static bool PrivateMember(string key) =>
        key.Length > 1 && key.StartsWith('_') && key.AsSpan().IndexOfAnyExcept('_') >= 0
        && System.Linq.Enumerable.All(key, c => char.IsAsciiLetterOrDigit(c) || c == '_')
        && key is not ("__name__" or "__doc__" or "__loader__" or "__package__" or "__spec__"
            or "__path__" or "__file__" or "__cached__" or "__builtins__" or "__dict__"
            or "__class__" or "__getattr__" or "__dir__" or "__all__" or "__annotations__"
            or "__annotate__" or "__import__" or "__initializing__");

    /// <summary>已有序列的唯一命名发布；只允许已完成的倒数第二个来源。</summary>
    public static void BindOrderedParentRead(string owner, string key)
    {
        var code = PyModules.StarCode(owner, owner, package: true);
        if (PyProvider.Current is not null || orderedPlans is null || !orderedPlans.TryGetValue(code, out var plan)
            || !PrivateMember(key) || PyModules.TryCached(owner, out _)
            || PyModules.HasOrderedChild(owner + "." + key))
            throw RefuseStar("unsupported publication or child discovery");
        var edge = new PublishedEdge(code, plan[^2], plan[^1], key);
        publishedEdges ??= new();
        if (publishedEdges.TryGetValue(code, out _) || publishedEdges.TryGetValue(edge.Reader, out _))
            throw RefuseStar("duplicate parent read");
        publishedEdges.Add(code, edge);
        publishedEdges.Add(edge.Reader, edge);
    }

    private static void CheckReadContext(PyModuleExecutionContext context, string owner)
    {
        if (PyProvider.Current is not null || !ReferenceEquals(context.Builtins, PyModuleBuiltins.Default)
            || RelativePackage(context.State) != owner)
            throw RefuseStar("invalid publication context");
        ImportGuard(context);
    }

    /// <summary>已完成的直接来源 → 父包。没有属性调用、预填槽或任意子导入。</summary>
    public static void PublishOrderedName(object context, string source, string key)
    {
        var execution = Context(context);
        if (!ActiveImports.Ordered.TryGetValue(execution, out var c))
            throw RefuseStar("no publishing owner");
        try
        {
            if (c.Edge is not { } e || c.Loading || c.Failed || c.Published is not null
                || c.Thread != Environment.CurrentManagedThreadId || c.Next != c.Sources.Length - 1
                || key != e.Key || source != e.Source.Name || !ReferenceEquals(c.Owner, e.Owner))
                throw RefuseStar("wrong publication site");
            var parent = StarGlobals(e.Owner, execution.State);
            CheckReadContext(execution, e.Owner.Name);
            var src = StarGlobals(e.Source, null);
            if (c.Issuer is null || !c.Issuer.TryGetTarget(out var issued) || !ReferenceEquals(issued, src)
                || PyModules.HasOrderedChild(e.Owner.Name + "." + key)
                || parent.TryGet(key, out _) || !src.TryGet(key, out var value) || value is null)
                throw RefuseStar("missing or changed publication; child discovery not authorized");
            parent.Set(key, value);
            c.Published = new WeakReference<object>(value);
        }
        catch { c.Failed = true; throw; }
    }

    // 只在实读时取活值。代际凭据不延长被替换值的寿命，不以名称或字典结构版本推断相同。
    private static object PublishedValue(OrderedCursor c, PublishedEdge e)
    {
        var parent = StarGlobals(e.Owner, c.Context.State);
        var source = StarGlobals(e.Source, null);
        if (c.Failed || !c.Loading || c.Thread != Environment.CurrentManagedThreadId
            || c.Next != c.Sources.Length - 1 || !ReferenceEquals(c.Edge, e)
            || !ActiveImports.Ordered.TryGetValue(c.Context, out var active) || !ReferenceEquals(c, active)
            || c.Issuer is null || !c.Issuer.TryGetTarget(out var issued) || !ReferenceEquals(source, issued)
            || c.Published is null || !c.Published.TryGetTarget(out var token)
            || !source.TryGet(e.Key, out var current) || !ReferenceEquals(current, token)
            || !parent.TryGet(e.Key, out var live) || live is null || !ReferenceEquals(current, live)
            || PyModules.HasOrderedChild(e.Owner.Name + "." + e.Key))
            throw RefuseStar("missing or changed published key; child discovery not authorized");
        CheckReadContext(c.Context, e.Owner.Name);
        return live;
    }

    private static void RunReaderSite(OrderedCursor c, PublishedEdge e)
    {
        _ = PublishedValue(c, e);
        bool cold = !PyModules.TryCached(e.Reader.Name, out var cached);
        if (cold)
        {
            if (!Reads.Pending.TryAdd(e.Reader, c)) throw RefuseStar("nested ordered reader");
        }
        else
        {
            // 失败父包重试：完成的读者保留其首次别名，不重读、不补挂、不比较旧别名和新父键。
            if (!States.TryGetValue(cached!, out var state)
                || !Reads.Completed.TryGetValue(state, out var proof) || !ReferenceEquals(proof, e))
                throw RefuseStar("unproven cached reader");
        }
        try { ImportStarCore(c.Context, e.Owner.Name, e.Reader.Name, stableOverlap: true, ordered: c); }
        finally { if (cold) Reads.Pending.Remove(e.Reader); }
    }

    private static void ExecuteReader(PyModuleExecutionContext context, PublishedEdge e, bool registered)
    {
        if (!registered || !Reads.Pending.TryGetValue(e.Reader, out var c) || c.Entered)
            throw RefuseStar("reader outside authorized cold import");
        c.Entered = true;
        _ = PublishedValue(c, e);
        _ = StarGlobals(e.Reader, context.State);
        Reads.Active.Add(context, c);
        try
        {
            e.Reader.Execute(context);
            if (!c.Consumed || c.Failed) throw RefuseStar("missing ordered parent read");
            Reads.Completed.Add(context.State, e);
        }
        finally { Reads.Active.Remove(context); }
    }

    /// <summary>仅当前直接读者的真实初始化 context 可以消费该键。</summary>
    public static void ReadOrderedParent(object context, string owner, string key)
    {
        var execution = Context(context);
        if (!Reads.Active.TryGetValue(execution, out var c)) throw RefuseStar("no active reader");
        try
        {
            if (c.Edge is not { } e || e.Owner.Name != owner || e.Key != key || c.Consumed
                || !Reads.Pending.TryGetValue(e.Reader, out var active) || !ReferenceEquals(c, active))
                throw RefuseStar("wrong parent read site");
            var dst = StarGlobals(e.Reader, execution.State);
            CheckReadContext(execution, owner);
            var parent = StarGlobals(e.Owner, c.Context.State);
            if (dst.TryGet(key, out _) || parent.TryGet(e.Reader.Name[(owner.Length + 1)..], out _))
                throw RefuseStar("unexpected reader binding");
            dst.Set(key, PublishedValue(c, e));
            c.Consumed = true;
        }
        catch { c.Failed = true; throw; }
    }
}

public static partial class PyModules
{
    internal static bool HasOrderedChild(string name) =>
        Registry.ContainsKey(name) || Cache.ContainsKey(name) || CandidateRoots.Contains(name)
        || ActiveUnavailable.ContainsKey(name);
}

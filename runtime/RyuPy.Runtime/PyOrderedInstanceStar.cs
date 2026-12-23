// 原生 JIT 的有序实例星号。绑定表仅属于本次实际登记的代码，不依赖可变的包属性。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    private static ConditionalWeakTable<PyCompiledModuleCode, PyCompiledModuleCode[]>? orderedPlans;

    private sealed class OrderedCursor(PyCompiledModuleCode owner, PyCompiledModuleCode[] sources,
        PyModuleExecutionContext context, PublishedEdge? edge)
    {
        internal readonly PyCompiledModuleCode Owner = owner;
        internal readonly PyCompiledModuleCode[] Sources = sources;
        internal readonly PyModuleExecutionContext Context = context;
        internal readonly PublishedEdge? Edge = edge;
        internal WeakReference<PyDict>? Issuer;
        internal WeakReference<object>? Published;
        internal bool Entered;
        internal bool Consumed;
        internal readonly int Thread = Environment.CurrentManagedThreadId;
        internal int Next;
        internal bool Loading;
        internal bool Failed;
    }

    private static class ActiveImports
    {
        internal static readonly ConditionalWeakTable<PyModuleExecutionContext, OrderedCursor> Ordered = new();
    }

    /// <summary>只由链接后启动代码在所有模块注册完毕后调用；锁定真实代码身份，不导入正文。</summary>
    public static void BindOrderedStarPlan(string owner, string sourceList)
    {
        if (PyProvider.Current is not null || owner.Length == 0 || owner.Contains('.')
            || PyModules.TryCached(owner, out _)) throw RefuseStar("invalid ordered owner");
        var code = PyModules.StarCode(owner, owner, package: true);
        if(HasStarDag(code))throw RefuseStar("conflicting package DAG");
        var names = sourceList.Split(',');
        var unique = new HashSet<string>(StringComparer.Ordinal);
        if (names.Length < 2) throw RefuseStar("incomplete ordered source list");
        var sources = new PyCompiledModuleCode[names.Length];
        for (int i = 0; i < names.Length; ++i)
        {
            string name = names[i];
            if (!name.StartsWith(owner + ".", StringComparison.Ordinal) || name.Length <= owner.Length + 1
                || name.IndexOf('.', owner.Length + 1) >= 0 || !unique.Add(name)
                || PyModules.TryCached(name, out _)) throw RefuseStar("invalid ordered source");
            sources[i] = PyModules.StarCode(name, owner, package: false);
        }
        // 登记与模块缓存一样在启动线程完成。弱键不固定已撤销的登记。
        orderedPlans ??= new();
        if (!orderedPlans.TryAdd(code, sources)) throw RefuseStar("duplicate ordered plan");
    }

    private static void ExecuteOrdered(PyCompiledModuleCode code, PyModuleExecutionContext context,
        PyCompiledModuleCode[] sources)
    {
        _ = StarGlobals(code, context.State);
        var cursor = new OrderedCursor(code, sources, context,
            publishedEdges is not null && publishedEdges.TryGetValue(code, out var edge) ? edge : null);
        if (cursor.Edge is { NamedFirst: true } first && HasNamedCollision(first))
            throw RefuseStar("named source has inactive competitor");
        ActiveImports.Ordered.Add(context, cursor);
        try
        {
            code.Execute(context);
            if (cursor.Failed || cursor.Loading || cursor.Next != sources.Length)
                throw RefuseStar("incomplete ordered initialization");
        }
        finally { ActiveImports.Ordered.Remove(context); }
    }

    /// <summary>每个直接星号语句消费下一条真实来源，绝不重播失败边。</summary>
    public static void ImportOrderedInstanceStar(object context, string owner, string source)
    {
        var execution = Context(context);
        if (!ActiveImports.Ordered.TryGetValue(execution, out var cursor))
            throw RefuseStar("no active ordered initialization");
        try
        {
            if (cursor.Thread != Environment.CurrentManagedThreadId || cursor.Loading || cursor.Failed
                || owner != cursor.Owner.Name || cursor.Next >= cursor.Sources.Length
                || source != cursor.Sources[cursor.Next].Name)
                throw RefuseStar("unexpected ordered site");
            cursor.Loading = true;
            if (cursor.Edge is { } edge && cursor.Next == cursor.Sources.Length - 1)
                RunReaderSite(cursor, edge);
            else if (cursor.Edge is { NamedFirst: true } first && cursor.Next == cursor.Sources.Length - 2)
            {
                // 先核对缓存代际和私有绑定，再调用正常导入。缺失不能触发第二次冷加载。
                _ = VerifyPublication(cursor, first);
                var loaded = LoadStarSource(context, owner, source, stableOverlap: true, ordered: cursor);
                _ = VerifyPublication(cursor, first);
                TransferStar(loaded.Parent, loaded.Module, loaded.Source, stableOverlap: true);
            }
            else
                ImportStarCore(context, owner, source, stableOverlap: true, ordered: cursor);
            if (cursor.Edge is { NamedFirst: false } e && cursor.Next == cursor.Sources.Length - 2)
                cursor.Issuer = new WeakReference<PyDict>(StarGlobals(e.Source, null));
            cursor.Next++;
            cursor.Loading = false;
        }
        catch { cursor.Failed = true; throw; }
    }
}

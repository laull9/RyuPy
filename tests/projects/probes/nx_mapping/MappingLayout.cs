// Isolated shape-only probe in RyuPy.Runtime.Tests, never linked into the CLI.
using System.Runtime.CompilerServices;
using Xunit;

namespace RyuPy.Runtime.Tests;

internal sealed class MappingLayout
{
    private static PyNotImplementedError Bad() => new("unverified mapping layout");
    internal sealed record Site(int Start, int End, string Name, int Parent, string? Slots);
    private readonly object code;
    private readonly Site[] sites;
    private readonly ConditionalWeakTable<ModuleExecutionSource, Execution> executions = new();
    private sealed class Execution
    {
        internal readonly List<PyClass> Classes = [];
        internal readonly List<PyTuple?> Declarations = [];
        internal PyClass? Pending;
        internal bool Fault;
    }

    internal MappingLayout(object source, Site[] frozen)
    {
        if (source is not CompiledCodeSource { IsInstance: false, LexicalStaticV1: false }) throw Bad();
        code = source;
        sites = (Site[])frozen.Clone();
        var names = new HashSet<string>(StringComparer.Ordinal);
        var depth = new int[sites.Length];
        for (int i = 0; i < sites.Length; ++i)
        {
            var s = sites[i];
            if (s.Start < (i == 0 ? 0 : sites[i-1].End) || s.End <= s.Start ||
                s.Parent < -1 || s.Parent >= i || !names.Add(s.Name) || !Ident(s.Name)) throw Bad();
            depth[i] = s.Parent < 0 ? 1 : depth[s.Parent] + 1;
            if (depth[i] > 3 || s.Parent >= 0 && !string.IsNullOrEmpty(s.Slots)) throw Bad();
            if (s.Slots is { Length: > 0 } raw)
            {
                string[] keys = raw.Split(',');
                if (keys.Length > 2 || !keys.All(Ident) || keys.Distinct().Count() != keys.Length) throw Bad();
            }
        }
    }

    private static bool Ident(string key) => key.Length > 0 && !char.IsAsciiDigit(key[0])
        && !key.StartsWith("__", StringComparison.Ordinal) && key.All(c => c == '_' || char.IsAsciiLetterOrDigit(c));

    private Execution Current()
    {
        if (PyTraceback.CallerSource(1).Origin is not ModuleExecutionSource owner
            || !ReferenceEquals(owner.Source, code)) throw Bad();
        var state = executions.GetValue(owner, _ => new());
        if (state.Fault) throw Bad();
        return state;
    }

    private PyClass Parent(Execution state, int index)
    {
        var root = PyAbc.RootType("Mapping");
        if (index == -1) return root;
        for (int i = index; i >= 0; i = sites[i].Parent)
        {
            var c = state.Classes[i];
            var s = sites[i];
            if (!c.IsCompletedOrdinaryLexicalBase || c.HasForeignHierarchy ||
                c.DirectBasesTuple().Items is not [PyClass basis] ||
                !ReferenceEquals(basis, s.Parent < 0 ? root : state.Classes[s.Parent]) ||
                c.Attributes.TryGetValue("__slots__", out var actual) != (s.Slots != null) ||
                !ReferenceEquals(actual, state.Declarations[i])) throw Bad();
            Guard(c);
            if (s.Slots is { Length: > 0 } raw)
                foreach (var key in raw.Split(','))
                    if (!c.Attributes.TryGetValue(key, out var v) || v is not PyInstanceSlotDescriptor descriptor
                        || descriptor.Name != key || !c.OwnsNativeDescriptor(descriptor)) throw Bad();
        }
        PyLexicalClassFactory.ValidateFamily(state.Classes[index]);
        return state.Classes[index];
    }

    private static void Guard(PyClass cls)
    {
        foreach (string key in cls.Attributes.Keys)
            if (key is "__new__" or "__init_subclass__" or "__class_getitem__" or "__getattr__"
                or "__getattribute__" or "__setattr__" or "__delattr__" or "__dict__" or "__weakref__"
                or "__class__" or "__bases__" or "__base__" or "__mro__" or "__mro_entries__") throw Bad();
    }

    // Ordinal and source range are frozen constants, never supplied by the Python namespace.
    internal PyClass Prepare(int ordinal, int start, int end, object?[] bases)
    {
        var e = Current();
        e.Fault = true;
        if (e.Pending != null || ordinal != e.Classes.Count || ordinal >= sites.Length) throw Bad();
        var site = sites[ordinal];
        if (site.Start != start || site.End != end || bases is not [PyClass basis]
            || !ReferenceEquals(basis, Parent(e, site.Parent))) throw Bad();
        var c = new PyClass(site.Name);
        c.PrepareMultipleBases([basis]);
        PyClassNamespaceMetadata.Capture(c);
        e.Pending = c;
        e.Fault = false;
        return c;
    }

    internal void Seal(int ordinal, PyClass c)
    {
        var e = Current();
        e.Fault = true;
        if (ordinal != e.Classes.Count || !ReferenceEquals(c, e.Pending) || c is null) throw Bad();
        var s = sites[ordinal];
        var basis = Parent(e, s.Parent);
        Guard(c);
        if (c.Attributes.ContainsKey("__abstractmethods__") ||
            c.Attributes.TryGetValue("__slots__", out var value) != (s.Slots != null)) throw Bad();
        if (s.Slots is { } raw)
        {
            string[] keys = raw.Length == 0 ? [] : raw.Split(',');
            if (value is not PyTuple tuple || tuple.GetType() != typeof(PyTuple) ||
                tuple.Items.Length != keys.Length) throw Bad();
            for (int i = 0; i < keys.Length; i++)
                if (tuple.Items[i] is not string key || key != keys[i] ||
                    basis.TryLookup(key, out _, out _) || c.Attributes.ContainsKey(key)) throw Bad();
            if (keys.Length > 0)
            {
                Array.Sort(keys, StringComparer.Ordinal);
                c.ConfigureNativeSlots(keys);
            }
        }
        PyOps.FinalizeOrdinaryClass(c);
        // No callbacks/decorators allowed between installation of sorted descriptors and restoration.
        if (s.Slots is { Length: > 0 }) c.Attributes["__slots__"] = value;
        PyLexicalClassFactory.ValidateFamily(c);
        if (c.DirectBasesTuple().Items is not [PyClass actual] || !ReferenceEquals(actual, basis)) throw Bad();
        e.Classes.Add(c);
        e.Declarations.Add((PyTuple?)value);
        e.Pending = null;
        e.Fault = false;
    }
}

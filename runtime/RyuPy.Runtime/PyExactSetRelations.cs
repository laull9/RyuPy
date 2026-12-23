using System.Collections.Generic;
using System.Numerics;

namespace RyuPy.Runtime;

/// <summary>Bounded mixed equality and partial ordering on real native set/frozenset storage.</summary>
internal static class PyExactSetRelations
{
    internal static int OrderForOperator(object left, object right, int op)
    {
        var a = Items(left);
        var b = Items(right);
        bool forward = op is PyOps.Lt or PyOps.Le;
        bool proper = op is PyOps.Lt or PyOps.Gt;
        bool matched = forward ? IsSubset(a, b, proper, "ordering") : IsSubset(b, a, proper, "ordering");
        // Order's callers interpret the sign under the SAME requested operator, including
        // lexicographic recursion. In particular, incomparable sets are false for every
        // relation, not equal, and must not be approximated by comparing counts.
        return forward ? (matched ? -1 : 1) : (matched ? 1 : -1);
    }

    private static HashSet<object> Items(object value) =>
        value is PySet set ? set.Items : ((PyFrozenSet)value).Items;

    internal static bool EqualMixed(PySet left, PyFrozenSet right) => EqualSets(left.Items, right.Items);

    internal static bool EqualMixed(PyFrozenSet left, PySet right) => EqualSets(left.Items, right.Items);

    private static bool EqualSets(HashSet<object> left, HashSet<object> right) =>
        left.Count == right.Count && IsSubset(left, right, proper: false, relation: "equality");

    private static bool IsSubset(HashSet<object> subset, HashSet<object> superset, bool proper, string relation)
    {
        // CPython checks length (strict vs non-strict), and an empty subset needs
        // no key comparison regardless of the contents of the other set.
        if (proper ? subset.Count >= superset.Count : subset.Count > superset.Count)
            return false;
        if (subset.Count == 0)
            return true;

        // CLR HashSet.Contains rehashes the probe. CPython uses stored entry hashes:
        // a user __hash__ may have changed or started throwing since insertion.
        // Both sets must prove pure stable keys: even an exact builtin probe can
        // collide with a custom key on the other side and invoke its equality.
        HashSet<object>? active = null;
        foreach (object key in subset)
            RequireStableKey(key, ref active, relation);
        foreach (object key in superset)
            RequireStableKey(key, ref active, relation);
        foreach (object key in subset)
            if (!superset.Contains(key))
                return false;
        return true;
    }

    private static void RequireStableKey(object? value, ref HashSet<object>? active, string relation)
    {
        if (value is null or PyNone or long or int or bool or double or BigInteger or string or PyBytes or PyComplex)
            return;
        if (value is PyFrozenSet frozen)
        {
            BeginNested(frozen, ref active, relation);
            foreach (object key in frozen.Items)
                RequireStableKey(key, ref active, relation);
            active!.Remove(frozen);
            return;
        }
        if (value?.GetType() == typeof(PyTuple))
        {
            var tuple = (PyTuple)value;
            BeginNested(tuple, ref active, relation);
            foreach (object? key in tuple.Items)
                RequireStableKey(key, ref active, relation);
            active!.Remove(tuple);
            return;
        }
        throw Unsupported(relation);
    }

    private static void BeginNested(object value, ref HashSet<object>? active, string relation)
    {
        // Normally immutable Python keys cannot form cycles. Refuse malformed
        // host-side storage rather than recursively enumerate it indefinitely.
        active ??= new HashSet<object>(ReferenceEqualityComparer.Instance);
        if (!active.Add(value))
            throw Unsupported(relation);
    }

    private static PyNotImplementedError Unsupported(string relation) =>
        new($"set cached-hash {relation} of user or unproven keys is not supported yet");
}

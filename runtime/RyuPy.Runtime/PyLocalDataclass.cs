// 仅记录普通词法类在本次成功装饰前后的版本；不让数据类成为合法普通祖先。
using System.Collections.Generic;
namespace RyuPy.Runtime;

public sealed partial class PyClass
{
    private sealed record LocalDataclass(string Qualname, long Version, bool Sealed);
    private LocalDataclass? _localDataclass;

    internal void RememberLocalDataclassOrigin(string origin)
    {
        if (IsCompletedOrdinaryLexicalBase && BaseClass is null && !HasMultipleInheritance
            && !HasSlotLayout && !HasForeignHierarchy && Attributes.GetValueOrDefault("__qualname__") is string name
            && origin == name && Attributes.GetValueOrDefault("__annotations__") is PyDict)
            _localDataclass = new LocalDataclass(origin, Version, false);
    }

    internal string? TakeLocalDataclassOrigin(bool frozen)
    {
        if (_localDataclass is not { Sealed: false } proof) return null;
        _localDataclass = null;
        if (frozen || Version != proof.Version || !IsCompletedOrdinaryLexicalBase
            || Attributes["__annotations__"] is not PyDict annotations || annotations.Count == 0) return null;
        foreach (object? key in annotations.Keys)
            if (key is not string field || field.StartsWith("__", System.StringComparison.Ordinal)) return null;
        foreach (var pair in Attributes)
        {
            if (pair.Key is "__module__" or "__qualname__" or "__annotations__" or "__doc__") continue;
            if (!annotations.Contains(pair.Key) || pair.Value is PyProperty or PyClassMethod or PyStaticMethod) return null;
        }
        return proof.Qualname;
    }

    internal void SealLocalDataclass(string origin) => _localDataclass = new LocalDataclass(origin, Version, true);

    internal bool IsSealedLocalDataclass => _localDataclass is { Sealed: true } proof
        && proof.Version == Version && DataclassActive && !DataclassFrozen && _ordinaryFinalized
        && BaseClass is null && !HasMultipleInheritance && !HasSlotLayout && !HasForeignHierarchy;

    internal string DataclassDisplayName => IsSealedLocalDataclass ? _localDataclass!.Qualname : Name;

    private void GuardLocalDataclassWrite()
    {
        if (_localDataclass is { Sealed: true })
            throw new PyNotImplementedError("local dataclass class mutation is not supported");
    }
}

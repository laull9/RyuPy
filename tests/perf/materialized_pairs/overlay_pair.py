"""一次性 D 工作树上的精确替换；普通 checkout、编译器、基准和默认行为均不改。"""
from pathlib import Path
from repeat import digest, git

EDITS = [
    (1, """// records聚合实验基础：探针只含两个精确string引用，命中不构造tuple；尚未接入默认MIR。
// 键域证明属于独立访问器，不给普通PyDict实例增加状态或分派；拒绝时调用者保留原tuple路径。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal readonly struct PyDictStringPair(string first, string second)
{
    internal readonly string First = first;
    internal readonly string Second = second;
}

public sealed partial class PyKeyComparer : IAlternateEqualityComparer<PyDictStringPair, object>
{
    bool IAlternateEqualityComparer<PyDictStringPair, object>.Equals(PyDictStringPair probe, object key) =>
        key.GetType() == typeof(PyTuple) && key is PyTuple { Items: [string first, string second] }
        && string.Equals(first, probe.First, StringComparison.Ordinal)
        && string.Equals(second, probe.Second, StringComparison.Ordinal);

""", """// records聚合实验基础：探针按两个精确string引用查找，命中不构造tuple；尚未接入默认MIR。
// 键域证明属于独立访问器，不给普通PyDict实例增加状态或分派；拒绝时调用者保留原tuple路径。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal readonly struct PyDictStringPair(string first, string second, PyDict.StringPairAccess? guard = null)
{
    internal readonly PyDict.StringPairAccess? Guard = guard;
    internal readonly string First = first;
    internal readonly string Second = second;
}

public sealed partial class PyKeyComparer : IAlternateEqualityComparer<PyDictStringPair, object>
{
    bool IAlternateEqualityComparer<PyDictStringPair, object>.Equals(PyDictStringPair probe, object key)
    {
        if (key.GetType() == typeof(PyTuple) && key is PyTuple { Items: [string first, string second] })
            return PyUnicodePoints.Equal(first, probe.First) && PyUnicodePoints.Equal(second, probe.Second);

        // CLR 可改写已入表 tuple.Items，字典的 Version 不变。不得跳过可能的用户比较后继续写入。
        probe.Guard?.Invalidate();
        return false;
    }

"""),
    (1, """        internal bool CheckDomain()
        {
            if (!ReferenceEquals(owner._index.Comparer, PyKeyComparer.Instance)) return false;
            if (_checkedVersion == owner.Version) return _safe;
""", """        internal void Invalidate() => _safe = false;

        private bool TryFind(string first, string second, out bool found, out int slot)
        {
            found = false;
            slot = -1;
            if (!CheckDomain()) return false;
            bool hit = owner._index.GetAlternateLookup<PyDictStringPair>()
                .TryGetValue(new(first, second, this), out slot);
            if (!_safe) return false;
            // 插入可能整理并重算所有存量键的 hash，包括探针未访问的槽。重核有整理风险的表。
            if (!hit && owner._tombstones >= MinTombstonesBeforeCompact && !CheckDomain(rescan: true))
                return false;
            found = hit;
            return true;
        }

        internal bool CheckDomain(bool rescan = false)
        {
            if (!ReferenceEquals(owner._index.Comparer, PyKeyComparer.Instance)) return false;
            if (!rescan && _checkedVersion == owner.Version) return _safe;
"""),
    (1, """            if (!CheckDomain()) return false;
            found = owner._index.GetAlternateLookup<PyDictStringPair>()
                .TryGetValue(new(first, second), out int slot);
""", """            if (!TryFind(first, second, out found, out int slot)) return false;
"""),
    (3, """            if (!CheckDomain()) return false;
            if (owner._index.GetAlternateLookup<PyDictStringPair>()
                .TryGetValue(new(first, second), out int slot))
""", """            if (!TryFind(first, second, out bool found, out int slot)) return false;
            if (found)
"""),
]


def install():
    p = Path('runtime/RyuPy.Runtime/PyDictStringPairProbe.cs')
    t = Path('runtime/RyuPy.Runtime.Tests/PyRecordsIncrementGuardTests.cs')
    assert not git('status', '--porcelain')
    assert digest(p) == '66dadc8971caa776b76a3bb7ac1be022a0beeb7059e0437cdae547bf3d5c584a'
    assert digest(t) == '02c0e775a366579dbce184df6f407a477fe089251897dc92644697644db4e72a'
    text = p.read_text()
    for count, old, new in EDITS:
        assert text.count(old) == count
        text = text.replace(old, new)
    p.write_text(text)
    extra = Path(__file__).with_name('cases.cs.inc').read_text()
    t.write_text(t.read_text().removesuffix('}\n') + '\n' + extra + '}\n')
    assert digest(p) == 'b1d4f784e6bf96684d92911dc4cc18182adb419e4d336641946eb0a9873acf20'
    assert digest(t) == '319553eb4a698f47e492b91fe8a3bf035f35e82d6ad1da4d59d1a50b90ee3fb4'
    git('add', '--', p, t)
    git('diff', '--cached', '--check')
    assert git('diff', '--cached', '--name-only').splitlines() == [str(t), str(p)]

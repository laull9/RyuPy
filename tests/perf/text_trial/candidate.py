"""只在经核对的 B 工作树加入精确字符串比较候选。"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
primary = root / "PyOps.cs"
rich = root / "PyForeignComparison.cs"
s = primary.read_text()
f = rich.read_text()
old = """        if (a is string sa && b is string sb)
        {
            return CompareOrdered(op, Math.Sign(PyUnicodePoints.Compare(sa, sb)));
        }
"""
assert s.count(old) == 1
s = s.replace(old, """        if (a is string sa && b is string sb)
            return CompareExactText(op, sa, sb);
""")
pos = s.index("    /// <summary>把三路比较结果")
helper = """    // CLR string 精确双侧不可覆写；相等无需计算排序位置，但仍要保留代理码点边界。
    private static bool CompareExactText(int op, string a, string b) =>
        op is Eq or Ne ? (op == Eq) == PyUnicodePoints.Equal(a, b)
            : CompareOrdered(op, Math.Sign(PyUnicodePoints.Compare(a, b)));

"""
pos_rich = f.index("        if (a is IPyForeignObject")
guard = """        if (a is string sa && b is string sb)
            return BoxBool(CompareExactText(op, sa, sb));
"""
primary.write_text(s[:pos] + helper + s[pos:])
rich.write_text(f[:pos_rich] + guard + f[pos_rich:])

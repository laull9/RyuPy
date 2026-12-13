"""仅改临时 B 的两个托管源文件，不改变工程、参数、基准或发布默认值。"""
import os
from pathlib import Path
import subprocess

BASE = "c790b95d12f98f0c85573e1ec28af95e85ee696f"
TREE = "49ce625d7960309add3269c5cab4fd67dac38ae2"
RESULT = "0c928b2bf1a65c90ec2069799cff3af108b4b826"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def replace(text, needle, body):
    if text.count(needle) != 1:
        raise ValueError(needle)
    return text.replace(needle, body)


def change():
    runtime = Path("runtime/RyuPy.Runtime")
    a, b = runtime / "PyForeignComparison.cs", runtime / "PyOps.cs"
    anchor = "        if (a is IPyForeignObject left) return left.RichCompare(op, b, false);"
    raw = replace(a.read_text(), anchor, """        // 两个精确字符串没有用户比较协议；混合值仍必须保留反向比较的原始结果。
        if (a is string sa && b is string sb) return BoxBool(CompareStrings(op, sa, sb));
""" + anchor)
    anchor = "        if (a is IPyForeignObject leftForeign) return leftForeign.Compare(op, b, false);"
    boolean = replace(b.read_text(), anchor, """        if (a is string sa && b is string sb) return CompareStrings(op, sa, sb);
""" + anchor)
    boolean = replace(boolean, """        if (a is string sa && b is string sb)
        {
            return CompareOrdered(op, Math.Sign(PyUnicodePoints.Compare(sa, sb)));
        }
""", "")
    anchor = "    /// <summary>把三路比较结果（负 / 零 / 正）换算成指定比较运算的布尔值。</summary>"
    boolean = replace(boolean, anchor, """    // 相等无需计算首个不同码点；仍由码点层区分 UTF-16 相同的显式代理对与单码点。
    private static bool CompareStrings(int op, string left, string right) => op switch
    {
        Eq => PyUnicodePoints.Equal(left, right),
        Ne => !PyUnicodePoints.Equal(left, right),
        _ => CompareOrdered(op, Math.Sign(PyUnicodePoints.Compare(left, right))),
    };

""" + anchor)
    a.write_text(raw)
    b.write_text(boolean)
    git("add", "--", a, b)
    git("diff", "--cached", "--check")
    assert git("diff", "--cached", "--name-only").splitlines() == [str(a), str(b)]
    assert git("write-tree") == RESULT


if __name__ == "__main__":
    assert __debug__ and Path.cwd() == Path(os.environ["RUNNER_TEMP"]).resolve() / "arm-b"
    assert git("rev-parse", "HEAD") == BASE and git("rev-parse", "HEAD^{tree}") == TREE
    assert not git("status", "--porcelain")
    change()
    print("临时候选源码树", RESULT)

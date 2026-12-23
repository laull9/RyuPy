"""冻结基线；只在一次性 D 树内替换精确字符串的布尔比较，逐文件并核整树。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repeat import BASE, TREES, ROOT, digest, git
from overlay import replace


def prepare(arm):
    assert git('rev-parse', 'HEAD^{tree}') == TREES['A'] and not git('status', '--porcelain')
    path = Path('runtime/RyuPy.Runtime/PyOps.cs')
    assert digest(path) == 'b152ac61be021f954f18619d8342dcbfc8e0116cbc9c7225434b1bc1f9a92aab'
    if arm == 'D':
        anchor = '        if (a is IPyForeignObject leftForeign) return leftForeign.Compare(op, b, false);'
        code = replace(path.read_text(), anchor, """        if (a is string sa && b is string sb) return CompareStrings(op, sa, sb);
""" + anchor)
        code = replace(code, """        if (a is string sa && b is string sb)
        {
            return CompareOrdered(op, Math.Sign(PyUnicodePoints.Compare(sa, sb)));
        }
""", "")
        anchor = "    /// <summary>把三路比较结果（负 / 零 / 正）换算成指定比较运算的布尔值。</summary>"
        code = replace(code, anchor, """    // 相等无需计算首个不同码点；仍由码点层区分 UTF-16 相同的显式代理对与单码点。
    private static bool CompareStrings(int op, string left, string right) => op switch
    {
        Eq => PyUnicodePoints.Equal(left, right),
        Ne => !PyUnicodePoints.Equal(left, right),
        _ => CompareOrdered(op, Math.Sign(PyUnicodePoints.Compare(left, right))),
    };

""" + anchor)
        path.write_text(code)
        assert digest(path) == 'c584069ecd6cc1c2fc7bf5fde7cf25a6d3a35bde45e61f0d13c401fe7bc1bc36'
        git('add', '--', path)
        git('diff', '--cached', '--check')
        assert git('diff', '--cached', '--name-only') == str(path)
    assert git('write-tree') == TREES[arm] and not git('diff', '--name-only')
    return {p.name: digest(p) for p in (path, path.with_name('PyForeignComparison.cs'))}


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    arm, = sys.argv[1:]
    base = Path(os.environ['RUNNER_TEMP']).resolve()
    assert arm in TREES and ROOT == base / ('arm-' + arm) and git('rev-parse', 'HEAD') == BASE
    assert subprocess.check_output(['dotnet', '--version'], text=True).strip() == '10.0.403'
    sources = prepare(arm)
    cli = base / ('cli-' + arm)
    with tempfile.TemporaryDirectory(dir=base) as t:
        target = Path(t) / 'target'
        subprocess.run(['cargo', 'build', '--locked', '--release', '-p', 'ryupy-cli',
                        '--target-dir', str(target)], check=True)
        shutil.copy2(target / 'release/ryupy', cli)
        dll, = target.glob('release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        runtime = digest(dll)
    assert not git('diff', '--name-only') and git('write-tree') == TREES[arm]
    data = dict(tree=TREES[arm], runtime=runtime, cli=digest(cli), sources=sources)
    print(arm, data)
    (base / 'evidence' / (arm + '.json')).write_text(json.dumps(data, indent=2))

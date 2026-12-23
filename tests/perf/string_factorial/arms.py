"""四个独立 CLI；只把前一轮已审核的双入口变更拆成两个布尔开关。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'string_compare'))
from overlay import BASE, TREE, RESULT, git, change, replace

TREES = dict(A=TREE, D='c078ed539ad7468eca57431876afcd69316793e3',
             V='94480bf04befd947784a14fb1895f3e544daa06c', B=RESULT)
FOREIGN = Path('runtime/RyuPy.Runtime/PyForeignComparison.cs')
OPS = FOREIGN.with_name('PyOps.cs')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def split(arm):
    if arm != 'A':
        change()  # 上一轮已经双重锚定的两个文件
    if arm == 'D':
        # 只保留 bool 入口，原 object 入口仍可通过原逻辑间接调用 bool 入口。
        FOREIGN.write_text(git('show', 'HEAD:' + str(FOREIGN)) + '\n')
        git('add', '--', FOREIGN)
    if arm == 'V':
        # 只保留 object 入口和它引用的共享私有函数；bool 入口逐字复原。
        mark = '    // 相等无需计算首个不同码点；'
        anchor = '    /// <summary>把三路比较结果（负 / 零 / 正）换算成指定比较运算的布尔值。</summary>'
        _, rest = OPS.read_text().split(mark)
        helper, _ = rest.split(anchor)
        original = git('show', 'HEAD:' + str(OPS)) + '\n'
        OPS.write_text(replace(original, anchor, mark + helper + anchor))
        git('add', '--', OPS)
    git('diff', '--cached', '--check')
    assert git('write-tree') == TREES[arm] and not git('diff', '--name-only')


def compile_cli(arm, base):
    assert Path.cwd() == base / ('arm-' + arm)
    assert git('rev-parse', 'HEAD') == BASE and git('rev-parse', 'HEAD^{tree}') == TREE
    assert not git('status', '--porcelain')
    split(arm)
    assert subprocess.check_output(['dotnet', '--version'], text=True).strip() == '10.0.403'
    cli = base / ('cli-' + arm)
    with tempfile.TemporaryDirectory(dir=base) as t:
        target = Path(t) / 'target'
        subprocess.run(['cargo', 'build', '--locked', '--release', '-p', 'ryupy-cli',
                        '--target-dir', str(target)], check=True)
        shutil.copy2(target / 'release/ryupy', cli)
        dll, = target.glob('release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        runtime = digest(dll)
    assert not git('diff', '--name-only') and git('write-tree') == TREES[arm]
    return dict(tree=TREES[arm], runtime=runtime, cli=digest(cli),
                sources={p.name: digest(p) for p in (FOREIGN, OPS)})


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ
    arm, = sys.argv[1:]
    assert arm in TREES
    base = Path(os.environ['RUNNER_TEMP']).resolve()
    data = compile_cli(arm, base)
    print(arm, data)
    (base / 'evidence' / (arm + '.json')).write_text(json.dumps(data, indent=2))

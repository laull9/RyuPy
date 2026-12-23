"""不改既有三臂驱动；保留首轮、六种顺序、独立诊断、实际清单和中文搬迁。"""
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from split_trial.pair import ROOT, RUNS, SEED, case, build, host_rid, measure

# 每个控制单独执行。动态参数迫使接收者在运行期才可知。
CONTROL = """def count(items, target):
    n = 0
    for i in range(12):
        for x in items:
            if x {op} target:
                n += 1
    return n

print(count([{items}] * 15000, {target}))
"""


def controls(name):
    if name == 'floats':
        return CONTROL.format(items='0.0, 1.0, 2.0, 3.0', op='==', target='1.0')
    if name == 'integers':
        return CONTROL.format(items='0, 1, 2, 3', op='==', target='1')
    assert name == 'order'
    return CONTROL.format(items='"buy", "view", "cart", "refund"', op='<', target='"cart"')


def negative(root, out, clis):
    src = HERE / 'negative.py'
    tmp = root / '解包'
    tmp.mkdir()
    env = dict(PATH='/nonexistent', HOME=str(root), TMPDIR=str(tmp), LC_ALL='C.UTF-8', PYTHONHASHSEED='0')
    expected = measure.run_once([sys.executable, '-B', str(src)], env, root, None)
    assert expected.exit_code == 0 and not expected.stderr and expected.stdout.endswith(b'ok\n')
    (out / 'negative.stdout').write_bytes(expected.stdout)
    for arm in 'AB':
        cmd, _ = build(root, out, src, clis[arm], arm)
        got = measure.run_once(cmd, env, root, None)
        assert (got.exit_code, got.stdout, got.stderr) == (0, expected.stdout, b''), (arm, got.stderr)
        assert not list(tmp.iterdir())


def main():
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    a, b, out = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    assert not out.is_relative_to(ROOT) and a.read_bytes() != b.read_bytes()
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    clis = {'A': a, 'B': b}
    report = dict(revision=os.environ['GITHUB_SHA'], seed=SEED, runs=RUNS,
                  mode='Linux native OneFile; warm pages, fresh processes, no disk flush',
                  peak='Linux wait4 max RSS; not a combined peak', stats='inner app; separate launches',
                  candidate='CompareExactText V2', rows=[])
    for i, name in enumerate(('records', 'strings', 'floats', 'integers', 'order')):
        with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as folder:
            src = ROOT / 'tests/benchmarks' / (name + '.py')
            if name not in ('records', 'strings'):
                src = out / (name + '.py')
                src.write_text(controls(name))
            report['rows'].append(case(Path(folder), out, src, clis, 'AB' if i % 2 == 0 else 'BA'))
        (out / 'pair.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as folder:
        negative(Path(folder), out, clis)
    report['negative_cp_exact'] = True
    (out / 'pair.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

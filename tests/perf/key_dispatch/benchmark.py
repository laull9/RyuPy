"""独立目录、同包内层与默认外壳；固定原始代码、真实 PE 调用、进程输出与先后方向。"""
from hashlib import sha256
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from candidate import ROOT, BASE, TREES, digest, host_rid
import repeat
from repeat import publish, orders, sample, contrast, spread, ROLES, PAIRS

ORACLES = {
    'records': '60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde',
    'dict_ops': 'ebc26004591405b2fd60edb91293085716ca624881c5acdf8cbccf0ab38c060f',
    'set_tuple': 'cd15c0fe97e3ea26187b46e88146f5cbcba136442585f7ea71d39a070d9c1b82',
    'strings': 'e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328',
}


def collect(base, work, name, order, arms):
    source = ROOT / 'tests/benchmarks' / (name + '.py')
    original = digest(source)
    cmd = {'C': [sys.executable, '-B', str(source)]}
    builds = {}
    for code in order:
        arm = {'I': 'A', 'J': 'D'}.get(code, code)
        builds[code] = publish(base, work, name, arm, arms[arm], code in 'IJ', cmd)
    assert set(cmd) == set(ROLES)
    calls = builds['A']['pe']['calls']
    assert all(b['pe']['calls'] == calls and b['source'] == original for b in builds.values())
    print(name, '本次实际 SDK 输入调用', calls, flush=True)
    if name != 'strings':
        assert any(c['name'] == 'SetItem' and c['signature'] == '0003011C1C1C' for c in calls)
    else:
        assert any(c['name'] == 'CompareValue' for c in calls)
    fingerprints = {k: b['native'] for k, b in builds.items()}
    fingerprints.update(X=builds['I']['outer'], Y=builds['J']['outer'])
    assert all(fingerprints[x] != fingerprints[y] for x, y in ('AD', 'IJ', 'XY'))
    assert all(digest(cmd[a][0]) == h for a, h in fingerprints.items())
    cwd, tmp = work / '空 目录', work / '解包'
    cwd.mkdir()
    tmp.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(work), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    expected = subprocess.check_output(cmd['C'], cwd=cwd, env=env, timeout=60)
    oracle = sha256(expected).hexdigest()
    assert oracle == ORACLES[name]

    def group(s):
        return dict(order=s, **{a: sample(cmd[a], cwd, env, expected) for a in s})

    warm = group('CADIJXY')
    rows = [group(s) for s in orders()]
    paired = {p: contrast(rows, *p) for p in PAIRS}
    for (x, y), metrics in paired.items():
        for k, result in metrics.items():
            result['blocks'] = [median(r[y][k] / r[x][k] for r in block) for block in (rows[:14], rows[14:])]
        print(name, x + y, metrics['exit_ns']['B_over_A']['median'], flush=True)
    levels = {a: {k: spread([r[a][k] for r in rows]) for k in rows[0][a]} for a in ROLES}
    assert digest(source) == original and all(digest(cmd[a][0]) == h for a, h in fingerprints.items())
    return dict(source=original, oracle=oracle, builds=builds, order=order, unscored=warm, rows=rows,
                paired=paired, levels=levels)


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    # 复用冻结七臂调度器；只替换固定输入、首尾树以及收集器里的调用点契约。
    repeat.BASE, repeat.TREES, repeat.ORACLES, repeat.collect = BASE, TREES, ORACLES, collect
    repeat.run(Path(os.environ['RUNNER_TEMP']).resolve())

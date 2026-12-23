"""用实际 NativeAOT 输入 PE 定位 ABI；计时不插桩、不汇报内存、不改原程序。"""
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from urllib.parse import unquote
import xml.etree.ElementTree as ET

ROOT = Path.cwd()
sys.path.insert(0, str(Path(__file__).resolve().parent))
from arms import BASE, TREE, TREES, git, digest
from pair import CASES, schedule, SEED
from benchlib import measure, suite
from benchlib.artifact import host_rid
from aot_pair_evidence import save_manifest
from records_profile.attribution import sample, spread
from onnx_cpu.report_pair import summarize

ROLES = dict(C='CPython', A='original', D='Compare only', V='CompareValue only', B='both')


def inspect(root, exe, name, runtime, inspector):
    # 原清单对普通文件只登记大小；独立计算实际 PE 摘要，另核对 Host 的真实输入路径。
    manifest = save_manifest(exe, root / 'meta', 'actual', name)
    pe_input, runtime_input = json.loads(manifest.read_bytes())['build_inputs']
    attempt, = (exe.parent.parent / (name + '.build')).glob('attempt-*')
    pe = attempt / (name + '.dll')
    dll = attempt / 'RyuPy.Runtime.dll'
    host = attempt / 'ryupy-aot-0/host/Host.csproj'
    xml = ET.parse(host)
    assert xml.findtext('.//PublishAot') == 'true'
    for file, item, role in ((pe, pe_input, 'compiled_managed_input'), (dll, runtime_input, 'runtime_managed_input')):
        assert file.is_file() and not file.is_symlink() and item['size'] == file.stat().st_size and item['role'] == role
        hint, = xml.findall(f'.//Reference[@Include="{file.stem}"]/HintPath')
        assert Path(unquote(hint.text)).resolve(strict=True) == file.resolve(strict=True)
    assert digest(dll) == runtime
    trace = json.loads(subprocess.check_output(['dotnet', inspector, pe], timeout=30))
    assert trace['assembly'] == name and trace['sha256'] == digest(pe)
    return dict(pe=trace, sdk_host=digest(host), runtime=runtime, native=digest(exe), manifest=digest(manifest))


def profile(rows, pair, key):
    x, y = pair
    pairs = [dict(A=r[x], B=r[y], order='AB' if r['order'].index(x) < r['order'].index(y) else 'BA')
             for r in rows]
    deltas = [r[y][key] - r[x][key] for r in rows]
    return dict(summary=summarize(pairs, key), delta_ns=spread(deltas),
                block_ratios=[median(r[y][key] / r[x][key] for r in rows[i:i+10]) for i in (0, 10, 20)])


def collect(bench, work, base, arms, order, inspector):
    source = digest(bench.path)
    cmd = {'C': [sys.executable, '-B', str(bench.path)]}
    builds = {}
    for arm in order:
        with tempfile.TemporaryDirectory(dir=work) as scratch:
            folder = Path(scratch)
            cli = base / ('cli-' + arm)
            assert digest(cli) == arms[arm]['cli']
            exe, _, error, status = measure.build_case(ROOT, cli, bench, folder, backend='aot', native=True)
            if not exe:
                raise RuntimeError((bench.name, arm, status, error))
            builds[arm] = inspect(folder, exe, bench.name, arms[arm]['runtime'], inspector)
            moved = work / ('搬迁 空格 ' + arm)
            exe.parent.rename(moved)
            cmd[arm] = [moved / exe.name]
        assert not exe.exists() and digest(cmd[arm][0]) == builds[arm]['native']
    assert all(builds[k]['pe']['calls'] == builds['A']['pe']['calls'] for k in order)
    print(bench.name, '本次实际 PE 调用', builds['A']['pe']['calls'], flush=True)
    (work / '空 目录').mkdir()
    tmp = work / '解包'
    tmp.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(work), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    _, expected = sample(cmd['C'], work, env)
    oracle = sha256(expected).hexdigest()
    if bench.name == 'records':
        assert oracle == '60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde'

    def one(a):
        row, _ = sample(cmd[a], work, env, expected)
        return {k: row[k] for k in ('wall_ns', 'cpu_ns', 'system_ns')}

    def group(s):
        return dict(order=s, **{a: one(a) for a in s})

    warm = group('CADVB')
    rows = [group(s.translate(str.maketrans('XY', 'DV'))) for s in schedule()]
    # AD、AV 是相对原版的单入口效果；VB、DB 是已有另一入口时的边际变化。
    metrics = ('wall_ns', 'cpu_ns')
    paired = {p: {k: profile(rows, p, k) for k in metrics} for p in ('AD', 'AV', 'AB', 'VB', 'DB', 'DV')}
    levels = {a: {k: spread([r[a][k] for r in rows]) for k in metrics} for a in ROLES}
    assert digest(bench.path) == source and all(digest(cmd[a][0]) == builds[a]['native'] for a in order)
    for p in paired:
        print(bench.name, p, paired[p]['wall_ns']['summary']['B_over_A']['median'], flush=True)
    return dict(source=source, oracle=oracle, builds=builds, order=order, unscored=warm,
                rows=rows, levels=levels, paired=paired)


def run(base):
    assert ROOT == base / 'arm-A' and git('rev-parse', 'HEAD') == BASE and git('write-tree') == TREE
    assert not git('diff', 'HEAD', '--name-only')
    folder = base / 'evidence'
    inspector = base / 'inspector/Inspect.dll'
    dest = folder / 'factorial.json'
    assert not dest.exists()
    arms = {a: json.loads((folder / (a + '.json')).read_text()) for a in TREES}
    assert all(arms[a]['tree'] == TREES[a] for a in TREES)
    assert all(len({arms[a][k] for a in TREES}) == 4 for k in ('runtime', 'cli'))
    benches = {b.name: b for b in suite.discover(ROOT / 'tests/benchmarks') if b.name in CASES}
    assert sorted(benches) == CASES
    data = dict(schema=1, base=BASE, harness=os.environ['GITHUB_SHA'], seed=SEED,
                roles=ROLES, arms=arms, python=digest(Path(sys.executable)), cases={})
    for name, order in zip(('records', 'strings', 'fib', 'bigint'), ('ADBV', 'DVAB', 'VBDA', 'BAVD'), strict=True):
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            data['cases'][name] = collect(benches[name], Path(tmp), base, arms, order, inspector)
        dest.write_text(json.dumps(data, indent=2))
    assert not git('diff', 'HEAD', '--name-only')
    data['complete'] = True
    dest.write_text(json.dumps(data, indent=2))


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    run(Path(os.environ['RUNNER_TEMP']).resolve())

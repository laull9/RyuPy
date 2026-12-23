"""原样程序的浅层帧观测。正式 CLI、同一观测二进制开/关三种口径不混用。"""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT, HERE = Path.cwd(), Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'tests/perf/string_repeat'), str(ROOT / 'tests/perf/native_samples')]
from repeat import git, digest, publish, sample, contrast, host_rid, ORACLES
from profile_native import setup, ORIGINAL

BASE = 'e9bcdd4a01ff5a6d2f8710e493caa281d7783bd1'
TREE = '1f174dbd4c96120a04e63bb8d636af7bc000a4d2'
PROBE = 'f5f55b3fd7d4ce7daf4b223966e120fc4f9d8722'
ROLES = dict(C='CPython', A='原目录', I='原包内层', X='原包外层',
             D='观测包内层关', E='观测包内层开', Y='观测包外层关', Z='观测包外层开')


def observer():
    assert git('rev-parse', 'HEAD^{tree}') == TREE and not git('status', '--porcelain')
    p = Path('runtime/RyuPy.Runtime/PyTraceback.cs')
    assert digest(p) == '20dd6d78933d3ec81abb75462d081cc3d36e3e9f1f0d734f1aa4f3e311a2f829'
    q = p.with_name('ShallowPhases.cs')
    assert not q.exists()
    text = p.read_text()
    a = '        _depth++;\n        return _depth;'
    b = '        if (depth >= 1 && depth <= _depth)\n        {'
    assert text.count(a) == text.count(b) == 1
    p.write_text(text.replace(a, '        _depth++;\n'
        '        if (ShallowPhases.Enabled && _depth <= 2) ShallowPhases.Enter(_depth, function);\n'
        '        return _depth;').replace(b, b + '\n'
        '            if (ShallowPhases.Enabled && depth <= 2) ShallowPhases.Leave((int)depth, _depth);'))
    shutil.copyfile(HERE / q.name, q)
    git('add', '--', p, q)
    git('diff', '--cached', '--check')
    assert git('diff', '--cached', '--name-only').splitlines() == [str(p), str(q)]
    print('observer:', git('write-tree'), flush=True)
    assert git('write-tree') == PROBE

def payload(inner, outer, scratch, pack):
    # 冻结 ONNX 镜像器仅接受 app/probe。这里核对原 ELF 的实际入口和完整目录，
    # 不重命名产物；临时压缩结果必须逐字且唯一命中官方外壳。
    import struct
    from onnx_cpu.stages.pack import unique
    raw, br = scratch / 'payload.raw', scratch / 'payload.br'
    dist, entry = inner.parent, inner.name.encode()
    nodes = sorted((p.relative_to(dist).as_posix().encode(), p) for p in dist.rglob('*'))
    assert 0 < len(nodes) <= 100_000
    with raw.open('xb') as f:
        f.write(b'RYUPYOF1' + struct.pack('<I', len(entry)) + entry + struct.pack('<I', len(nodes)))
        for name, p in nodes:
            assert 0 < len(name) <= 4096 and not p.is_symlink() and (p.is_file() or p.is_dir())
            f.write(struct.pack('<I', len(name)) + name)
            size = p.stat().st_size if p.is_file() else 0
            f.write(struct.pack('<BIQ', p.is_file(), p.stat().st_mode & 0o777, size))
            if p.is_file():
                with p.open('rb') as src:
                    shutil.copyfileobj(src, f)
        f.write(b'ENDOF001')
    subprocess.run(['dotnet', pack], check=True, cwd=scratch, timeout=600)
    return dict(nodes=len(nodes), raw=raw.stat().st_size, raw_sha256=digest(raw),
                compressed=br.stat().st_size, compressed_sha256=digest(br), offset=unique(outer, br))



def schedule():
    keys = list(ROLES)
    # 偶数 Williams 方阵：每轮各占一次每个位置、每对有向相邻各一次。
    rows = [''.join(keys[(i + j) % 8] for i in (0, 1, 7, 2, 6, 3, 5, 4)) for j in range(8)]
    assert all(Counter(c) == Counter(keys) for c in zip(*rows, strict=True))
    assert Counter((x, y) for s in rows for x, y in zip(s, s[1:])) == Counter(
        (x, y) for x in keys for y in keys if x != y)
    return rows + [r[::-1] for r in rows] + rows[4:] + rows[:4]


def decode(path, elapsed):
    first, *lines = path.read_text().splitlines()
    assert int(first) == 10**9  # Linux Stopwatch ticks，Pause 使用 100ns ticks。
    names = ['<module>', 'generate', 'parse'] + ['summarize'] * 4
    rows = []
    keys = ('ns', 'bytes', 'gen0', 'gen1', 'gen2', 'pause_100ns')
    for line, name in zip(lines, names, strict=True):
        label, *v = line.split('\t')
        assert label == name and len(v) == 12
        start, stop = [list(map(int, a)) for a in (v[:6], v[6:])]
        d = [y - x for x, y in zip(start, stop, strict=True)]
        assert 0 < d[0] < elapsed and d[1] > 0 and min(d) >= 0
        if start[-1] == -1 or stop[-1] == -1:
            assert start[-1] == stop[-1] == -1
            d[-1] = None
        rows.append(dict(name=name, start=start, stop=stop, **dict(zip(keys, d))))
    ordered = [rows[0]['start']] + [r[k] for r in rows[1:] for k in ('start', 'stop')] + [rows[0]['stop']]
    assert all(a == tuple(sorted(a)) for a in zip(*ordered, strict=True))
    return rows


def prepare(base):
    setup(base)
    inspector = base / 'tool/Inspect.cs'
    text = inspector.read_text()
    anchor = '"m0_summarize" or "m0_weight"'
    assert text.count(anchor) == 1
    inspector.write_text(text.replace(anchor, anchor + ' or "m0_generate" or "m0_parse"'))
    src = ROOT / 'runtime/RyuPy.OneFile'
    (base / 'pack').mkdir()
    for name in ('Pack.cs', 'Pack.csproj'):
        shutil.copyfile(src / name, base / 'pack' / name)


def build(base, arm):
    tree = TREE if arm == 'A' else PROBE
    assert git('write-tree') == tree and not git('diff', '--name-only')
    cli = base / ('cli-' + arm)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        target = Path(tmp) / 'target'
        subprocess.run(['cargo', 'build', '--locked', '--release', '-p', 'ryupy-cli',
                        '--target-dir', str(target)], check=True)
        shutil.copy2(target / 'release/ryupy', cli)
        dll, = target.glob('release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        result = dict(tree=tree, cli=digest(cli), runtime=digest(dll))
    assert git('write-tree') == tree and not git('diff', '--name-only')
    (base / (arm + '.json')).write_text(json.dumps(result))


def run(base, work):
    import repeat
    repeat.payload = payload
    arms = {a: json.loads((base / (a + '.json')).read_bytes()) for a in 'AD'}
    assert all(arms['A'][k] != arms['D'][k] for k in ('tree', 'runtime', 'cli'))
    source = ROOT / 'tests/benchmarks/records.py'
    assert digest(source) == ORIGINAL
    cmd = {'C': [Path(sys.executable), '-BS', str(source)]}
    builds = {role: publish(base, work, 'records', arm, arms[arm], single, cmd)
              for role, arm, single in [('A', 'A', False), ('I', 'A', True), ('D', 'D', True)]}
    calls = builds['A']['pe']['calls']
    assert all(b['pe']['calls'] == calls and b['source'] == ORIGINAL for b in builds.values())
    for caller in ('m0_generate', 'm0_parse', 'm0_summarize', 'm0_weight'):
        seen = {c['name'] for c in calls if c['caller'] == caller}
        assert seen & {'PyTraceback.PushFrame', 'PyTraceback.PushFrameWithOrigin'}
        assert 'PyTraceback.PopTo' in seen
    cmd['D'], cmd['Z'] = cmd.pop('J'), cmd['Y']
    cmd['E'] = cmd['D']
    pins = {k: digest(cmd[k][0]) for k in ROLES}
    assert pins['I'] == builds['I']['native'] and pins['X'] == builds['I']['outer']
    assert pins['D'] == pins['E'] == builds['D']['native'] and pins['Y'] == pins['Z'] == builds['D']['outer']
    assert pins['D'] != pins['I'] and pins['Y'] != pins['X'] and pins['A'] == builds['A']['native']
    cwd, tmp, home = [work / name for name in ('空 目录', '解包', '隔离')]
    for d in (cwd, tmp, home):
        d.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(home), LC_ALL='C.UTF-8',
               PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1', PYTHONHASHSEED='0')
    expected = subprocess.check_output(cmd['C'], env=env, cwd=cwd, timeout=60)
    from hashlib import sha256
    assert sha256(expected).hexdigest() == ORACLES['records']
    receipt = home / 'phases.tsv'

    def group(order):
        row = dict(order=order)
        for k in order:
            enabled = k in 'EZ'
            assert not receipt.exists()
            env_k = dict(env, RYUPY_SHALLOW_PHASES='1') if enabled else env
            r = row[k] = sample(cmd[k], cwd, env_k, expected)
            assert receipt.exists() == enabled
            if enabled:
                r['frames'] = decode(receipt, r['exit_ns'])
                receipt.unlink()
        return row

    report = dict(schema=1, base=BASE, probe=PROBE, tree=TREE, roles=ROLES, pins=pins,
                  harness=os.environ['GITHUB_SHA'], arms=arms, builds=builds, oracle=ORACLES['records'],
                  warmup=group(''.join(ROLES)), rows=[], complete=False)
    output = base / 'phases.json'
    assert not output.exists()
    for order in schedule():
        report['rows'].append(group(order))
        output.write_text(json.dumps(report, ensure_ascii=False))
    assert digest(source) == ORIGINAL and all(digest(cmd[k][0]) == pins[k] for k in ROLES)
    assert not git('status', '--porcelain') and git('write-tree') == TREE
    report['paired'] = {p: contrast(report['rows'], *p) for p in ('CA', 'CI', 'CX', 'IX', 'ID', 'XY', 'DE', 'YZ', 'IE', 'XZ')}
    report['complete'] = True
    output.write_text(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and 'RYUPY_RUNTIME_DIR' not in os.environ
    assert sys.version_info[:3] == (3, 12, 13)
    assert git('rev-parse', 'HEAD') == BASE and git('rev-parse', 'HEAD^{tree}') == TREE
    assert not git('status', '--porcelain')
    base = Path(os.environ['RUNNER_TEMP']).resolve()
    mode, = sys.argv[1:]
    if mode == 'A':
        prepare(base)
        build(base, mode)
    elif mode == 'D':
        observer()
        build(base, mode)
    else:
        assert mode == 'run'
        with tempfile.TemporaryDirectory(dir=base) as folder:
            run(base, Path(folder))

"""同宿主原件、真实 NativeAOT 输入、独立目录及同包内外。只在 D 开启已有实验。"""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT, HERE = Path.cwd(), Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'tests/perf' / d) for d in ('frame_phases', 'key_dispatch')]
import observe
import repeat
import candidate
import benchmark
from repeat import git, digest, host_rid, publish, sample, orders, PAIRS, contrast
sys.path.insert(0, str(HERE))
from overlay_pair import install

BASE = '15877c4c9fd6b53ffc03464fb9a04b38f8aa1cb2'
TREES = dict(A='ae7c3dd04329648cdc0934fa4952309da3a86e89', D='446a70f93d4802966b293c684916da8992c16743')
ORACLE = 'cd8cd63cdfaf438bc3d3fccf3d6ddc1e9d561faf17cfff1c5adef044ccb9b838'
FLAG = '--experimental-records-increment'
GUARD = 'PyRecordsIncrement.TryMaterialized'


def prepare(base):
    observe.prepare(base)
    # 展开到所有实际 PE 方法，保留守卫、普通调用和回退站点。复用预解码器，不执行被查程序集。
    p = base / 'tool/Inspect.cs'
    text = p.read_text()
    anchor = ' || md.GetString(method.Name) is not ("m0_summarize" or "m0_weight" or "m0_generate" or "m0_parse")'
    assert text.count(anchor) == 1
    p.write_text(text.replace(anchor, ''))


def diagnostics(base, cli, runtime):
    # 不以静态 call 数冒充执行。专用非计时构建；真源经独立目录、删除输入后运行。
    import secrets
    from types import SimpleNamespace
    from benchlib.artifact import verified_native
    sys.path.insert(0, str(ROOT / 'tests/perf'))
    from records_source_trial import trace
    results = {}
    for original, counts in ((ROOT / 'tests/benchmarks/records.py', (240000, 0)),
                             (HERE / 'protocol.py', (6, 6))):
        with tempfile.TemporaryDirectory(dir=base) as temp:
            case = Path(temp)
            with tempfile.TemporaryDirectory(dir=case) as inner:
                work = Path(inner)
                src = work / original.name
                shutil.copyfile(original, src)
                out = work / 'out'
                p = subprocess.run([cli, 'build', src, '--native', '--aot', '-o', out], cwd=work,
                                   check=True, capture_output=True, text=True, timeout=1200)
                exe = verified_native(out, SimpleNamespace(name=src.stem), p.stderr, mode='standalone')
                evidence = repeat.inspect(work, exe, src.stem, runtime, base / 'inspector/Inspect.dll')
                hits = [c for c in evidence['pe']['calls'] if c['name'] == GUARD]
                expected = ['m0_summarize'] if src.stem == 'records' else ['m0_consume', 'm0_step']
                assert sorted(c['caller'] for c in hits) == expected, hits
                dest = case / '搬迁 test'
                exe.parent.rename(dest)
            deployed = dest / original.stem
            assert not work.exists() and digest(deployed) == evidence['native']
            oracle = subprocess.check_output([sys.executable, '-IBS', original])
            token, path = secrets.token_hex(16), case / 'probe.json'
            env = dict(PATH='/nonexistent', HOME=str(case), TMPDIR=str(case), LC_ALL='C.UTF-8',
                       RYUPY_RECORDS_GUARD_TRACE=str(path), RYUPY_RECORDS_GUARD_TOKEN=token)
            p = subprocess.run([deployed], cwd=case, env=env, check=True, capture_output=True, timeout=60)
            assert p.stdout == oracle and not p.stderr
            observe_counts = json.loads(path.read_bytes())
            print(original.name, observe_counts, flush=True)
            trace(observe_counts, token, counts)
            results[original.name] = dict(evidence=evidence, observed=observe_counts,
                                          source=digest(original), oracle=repeat.sha256(oracle).hexdigest())
    return results


def build(base, arm):
    tree = TREES['A' if arm == 'A' else 'D']
    assert ROOT == base / ('arm-' + ('D' if arm == 'N' else arm))
    features = []
    if arm == 'A':
        prepare(base)
    elif arm == 'N':
        features = ['--features', 'records-increment-diagnostics']
    else:
        install()
        features = ['--features', 'records-increment-experiment']
    assert git('write-tree') == tree and not git('diff', '--name-only')
    cli = base / ('cli-' + arm)
    binary = cli if arm == 'A' else base / ('enabled-' + arm)
    with tempfile.TemporaryDirectory(dir=base) as folder:
        t = Path(folder) / 'target'
        subprocess.run(['cargo', 'build', '--locked', '--release', '-p', 'ryupy-cli',
                        '--target-dir', t, *features], check=True)
        shutil.copy2(t / 'release/ryupy', binary)
        dll, = t.glob('release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        runtime = digest(dll)
        mode = 'diagnostic' if arm == 'N' else 'normal'
        audit = json.loads(subprocess.check_output(['dotnet', base / 'audit/Audit.dll', dll, mode]))
        assert audit['sha256'] == runtime and audit['mode'] == mode
    if arm != 'A':
        # 仅编译命令增加实验 flag。计时与搬迁执行的是原始发布入口，不经过包装脚本。
        cli.write_text(f'#!/bin/sh\nexec {shlex.quote(str(binary))} "$@" {FLAG}\n')
        cli.chmod(0o700)
    candidate.HERE, candidate.ORACLE = HERE, ORACLE
    proof = diagnostics(base, cli, runtime) if arm == 'N' else candidate.protocol(base, arm, cli, runtime)
    assert git('write-tree') == tree and not git('diff', '--name-only')
    result = dict(tree=tree, features=features, binary=digest(binary), runtime=runtime,
                  cli=digest(cli), audit=audit, protocol=proof)
    (base / 'evidence' / (arm + '.json')).write_text(json.dumps(result))


def verify(name, builds):
    for x, y in ('AI', 'DJ'):
        assert builds[x]['pe']['calls'] == builds[y]['pe']['calls']
    for role in 'AD':
        calls = builds[role]['pe']['calls']
        hits = [c for c in calls if c['name'] == GUARD]
        assert all(c['signature'] == '0002021C1C' for c in hits)
        if role == 'A' or name in ('strings', 'set_tuple'):
            assert not hits
        elif name == 'records':
            hit, = hits
            assert hit['caller'] == 'm0_summarize'
            source = [c['name'] for c in calls if c['caller'] == hit['caller']]
            assert source.count('PyOps.SetItem') == 2
            assert source.count('PyPic.CallCapturedMethod2') >= 2
            assert 'PyOps.MakeTuple' in source and 'PyPic.GetAttr' in source
        else:
            # 整数键对照即使语法命中也必须拒绝；不能把 guard 出现当作真实快路命中。
            assert name == 'dict_ops' and len(hits) <= 1
        print(name, role, 'guard sites', hits, flush=True)


def collect(base, work, name, order, arms):
    source = ROOT / 'tests/benchmarks' / (name + '.py')
    original = digest(source)
    cmd = {'C': [Path(sys.executable), '-BS', str(source)]}
    builds = {}
    for code in order:
        arm = 'A' if code in 'AI' else 'D'
        builds[code] = publish(base, work, name, arm, arms[arm], code in 'IJ', cmd)
    assert all(b['source'] == original for b in builds.values())
    verify(name, builds)
    pins = {k: digest(v[0]) for k, v in cmd.items()}
    assert set(pins) == set(repeat.ROLES)
    assert all(pins[k] == b['native'] for k, b in builds.items())
    assert pins['X'] == builds['I']['outer'] and pins['Y'] == builds['J']['outer']
    cwd, tmp = work / '空 目录', work / '解包'
    cwd.mkdir()
    tmp.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(work), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    expected = subprocess.check_output(cmd['C'], cwd=cwd, env=env, timeout=60)
    assert repeat.sha256(expected).hexdigest() == benchmark.ORACLES[name]

    def group(s):
        return dict(order=s, **{k: sample(cmd[k], cwd, env, expected) for k in s})

    warm = group('CADIJXY')
    # 14 个完整 Williams 组 + 5 对镜像，保留每个对照 12:12 的先后顺序。
    sequences = orders()
    first = [s for s in sequences[14:] if s < s[::-1]][:5]
    rows = [group(s) for s in sequences[:14] + first + [s[::-1] for s in first]]
    assert len(rows) == 24
    paired = {p: contrast(rows, *p) for p in PAIRS}
    assert digest(source) == original and all(digest(cmd[k][0]) == h for k, h in pins.items())
    print(name, {k: paired[k]['exit_ns']['B_over_A']['median'] for k in PAIRS}, flush=True)
    return dict(source=original, oracle=benchmark.ORACLES[name], builds=builds, pins=pins,
                order=order, unscored=warm, rows=rows, paired=paired)


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    assert git('rev-parse', 'HEAD') == BASE and git('rev-parse', 'HEAD^{tree}') == TREES['A']
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    base = Path(os.environ['RUNNER_TEMP']).resolve()
    mode, = sys.argv[1:]
    if mode == 'run':
        repeat.BASE, repeat.TREES, repeat.ORACLES = BASE, TREES, benchmark.ORACLES
        repeat.collect, repeat.payload = collect, observe.payload
        pin = json.loads((base / 'evidence/D.json').read_bytes())['binary']
        assert digest(base / 'enabled-D') == pin
        models = [json.loads((base / f'evidence/{k}.json').read_bytes()) for k in 'ADN']
        assert all(len({a[k] for a in models}) == 3 for k in ('runtime', 'binary'))
        repeat.run(base)
        assert digest(base / 'enabled-D') == pin
    else:
        assert mode in ('A', 'D', 'N')
        build(base, mode)

"""仅复验 bool 入口：独立目录、默认 OneFile 真外壳、同包内层与 CPython 交叉配对。"""
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import sys
import tempfile
from time import monotonic_ns

# 从固定原树加载上轮 SDK 输入检查器、镜像器和配对统计，不加载试验分支的运行时。
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / 'tests/perf/string_factorial'))
from run import inspect, git, digest, measure, suite, host_rid
from benchlib.artifact import image_header
from cpython.onefile_support import audit_onefile_output
from cpython.support import check_generated_entry
from onnx_cpu.stages.pack import mirror, unique
from onnx_cpu.report_pair import SEED as BOOT_SEED
from records_pack.timing import schedule, contrast, SEED
from records_profile.attribution import spread

BASE = 'f56a4ada387ade9b157e286348b15ab05a2b51f2'
TREES = dict(A='d1a9f806fdc6dc2b6df9e299ed25038c1a28a614', D='58444e8074a61370700c933a4ffdb437c7fe522d')
ROLES = dict(C='CPython', A='原目录', D='候选目录', I='原内层', J='候选内层', X='原单文件', Y='候选单文件')
PAIRS = ('AD', 'IJ', 'XY', 'CA', 'CD', 'CI', 'CJ', 'CX', 'CY', 'IX', 'JY')
# 上次冻结原件；每次仍以同组 CPython 实际字节为准。
ORACLES = {
    'records': '60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde',
    'strings': 'e17b61893a996b4ad27224fa02531edc5e4987c96b032f76efff1c8a0269c328',
    'fib': 'c226b49eb6c933aba74703106b3cb02eb7cae78ebfb510d6fe938cad5b8ca23e',
    'bigint': '8753a0e51303c3be337d01a782933a7ac7e2ad4a2b4f1f7b6a5ba4ff8f1826fc',
}


def orders():
    # 每14轮内各位置、每一对相邻有向次序都出现两次。
    result = [s.translate(str.maketrans('CDABEFK', 'CADIJXY')) for s in schedule()]
    assert len(result) == 28
    for group in (result[:14], result[14:]):
        assert all(Counter(s) == Counter(ROLES.keys()) for s in group)
        assert all(Counter(col) == Counter({a: 2 for a in ROLES}) for col in zip(*group, strict=True))
        assert Counter((x, y) for s in group for x, y in zip(s, s[1:])) == Counter(
            {p: 2 for p in permutations(ROLES, 2)})
    return result


def payload(inner, outer, scratch, pack):
    # 镜像器默认写入三字节入口 app；仅按格式替换入口，再逐字匹配实际官方压缩资源。
    temp, raw, br = (scratch / ('payload.' + ext) for ext in ('temp', 'raw', 'br'))
    result = mirror(inner.parent, temp)
    name = inner.name.encode()
    with temp.open('rb') as old, raw.open('xb') as out:
        assert old.read(15) == b'RYUPYOF1\x03\0\0\0app'
        out.write(b'RYUPYOF1' + struct.pack('<I', len(name)) + name)
        shutil.copyfileobj(old, out)
    assert raw.stat().st_size == result['raw'] - 3 + len(name)
    subprocess.run(['dotnet', pack], check=True, cwd=scratch, timeout=600)
    return dict(result, raw=raw.stat().st_size, raw_sha256=digest(raw),
                compressed=br.stat().st_size, compressed_sha256=digest(br), offset=unique(outer, br))


def publish(base, work, name, arm, manifest, single, cmd):
    # 四次完全独立构建，给编译器的入口副本与原构建目录都在计时前删除。
    cli = base / ('cli-' + arm)
    assert digest(cli) == manifest['cli']
    with tempfile.TemporaryDirectory(dir=work) as folder:
        scratch = Path(folder)
        src = scratch / (name + '.py')
        shutil.copyfile(ROOT / 'tests/benchmarks' / src.name, src)
        start = monotonic_ns()
        if single:
            out = scratch / 'out'
            proc = subprocess.run([cli, src, '--native', '--onefile', '-o', out],
                                  cwd=scratch, check=True, capture_output=True, timeout=1200)
            outer = audit_onefile_output(out, name)
            check_generated_entry(proc.stderr, outer)
            exe = out / (name + '.dist') / name
        else:
            exe, _, error, status = measure.build_case(ROOT, cli, suite.parse_header(src), scratch,
                                                        backend='aot', native=True)
            if not exe:
                raise RuntimeError((name, arm, status, error))
        elapsed = monotonic_ns() - start
        meta = inspect(scratch, exe, name, manifest['runtime'], base / 'inspector/Inspect.dll')
        meta.update(build_ns=elapsed, source=digest(src), cli=manifest['cli'], arm=arm)
        if single:
            meta.update(outer=digest(outer), outer_bytes=outer.stat().st_size,
                        payload=payload(exe, outer, scratch, base / 'packer/Pack.dll'))
            images = [('I' if arm == 'A' else 'J', exe), ('X' if arm == 'A' else 'Y', outer)]
        else:
            images = [(arm, exe)]
        for role, image in images:
            image_header(image, 'linux-x64')
            assert role not in cmd and not image.is_symlink() and not image.parent.is_symlink()
            moved = work / ('搬迁 空格 ' + role)
            image.parent.rename(moved)
            cmd[role] = [moved / name]
    assert not scratch.exists()
    return meta


def sample(cmd, cwd, env, expected):
    # 时钟覆盖启动、解包、运行、退出与清理；首字节包含此前业务计算，不当作解码耗时。
    tmp = Path(env['TMPDIR'])
    assert not any(cwd.iterdir()) and not any(tmp.iterdir())
    with tempfile.TemporaryFile() as err:
        start = monotonic_ns()
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, bufsize=0,
                                stdout=subprocess.PIPE, stderr=err)
        with proc.stdout as pipe:
            first = pipe.read(1)
            seen = monotonic_ns()
            output = first + pipe.read()
        _, status, r = os.wait4(proc.pid, 0)
        stop = monotonic_ns()
        proc.returncode = os.waitstatus_to_exitcode(status)
        err.seek(0)
        assert proc.returncode == 0 and first and output == expected and not err.read()
    assert not any(cwd.iterdir()) and not any(tmp.iterdir()) and r.ru_utime + r.ru_stime > 0
    return dict(first_byte_ns=seen-start, exit_ns=stop-start, cpu_ns=round((r.ru_utime+r.ru_stime)*1e9),
                system_ns=round(r.ru_stime*1e9))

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
    if name == 'fib':
        assert not calls
    else:
        call, = calls
        assert call['name'] == 'CompareValue' and call['signature'] == '00031C081C1C'
        assert any(line.endswith(':call:Truthy') for line in call['context'])
        if name in ('records', 'strings'):
            marker = 'buy' if name == 'records' else 'o'
            assert any(line.endswith(':ldstr:' + marker) for line in call['context'])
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


def run(base):
    assert ROOT == base / 'arm-A' and git('rev-parse', 'HEAD') == BASE and git('write-tree') == TREES['A']
    assert not git('diff', 'HEAD', '--name-only')
    folder = base / 'evidence'
    dest = folder / 'repeat.json'
    assert not dest.exists()
    arms = {k: json.loads((folder / (k + '.json')).read_text()) for k in TREES}
    assert all(arms[k]['tree'] == TREES[k] for k in TREES)
    assert all(arms['A'][k] != arms['D'][k] for k in ('runtime', 'cli'))
    data = dict(schema=1, base=BASE, harness=os.environ['GITHUB_SHA'], seed=SEED, bootstrap_seed=BOOT_SEED,
                roles=ROLES, arms=arms, python=digest(Path(sys.executable)), cases={},
                scope='预热缓存下的新进程，计入启动及清理；首字节含此前计算，不是冷启动或纯解包。')
    for name, order in zip(ORACLES, ('ADJI', 'DIAJ', 'IJDA', 'JAID'), strict=True):
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            data['cases'][name] = collect(base, Path(tmp), name, order, arms)
        dest.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    assert not git('diff', 'HEAD', '--name-only')
    assert all(digest(base / ('cli-' + k)) == arms[k]['cli'] for k in TREES)
    data['complete'] = True
    dest.write_text(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    assert 'RYUPY_RUNTIME_DIR' not in os.environ
    run(Path(os.environ['RUNNER_TEMP']).resolve())

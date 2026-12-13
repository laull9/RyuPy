"""Linux x64：真实 records 原件、同一 ELF 裸跑、同载荷解包与分段诊断严格分离。"""
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import random
from statistics import median, quantiles
import struct
import subprocess
import sys
import tempfile
import time
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(ROOT / 'tests'), str(ROOT / 'tests/general_projects')]
from aot_pair_evidence import save_manifest
from benchlib import measure
from benchlib.artifact import image_header, host_rid
from cpython.onefile_support import audit_onefile_output
from cpython.support import check_generated_entry
from records_profile.payload import republish
from onnx_cpu.stages.trace import schedule

SEED = 49041471635
ORIGINAL = '4827c7745ff004a2d21d55c44db13a792d6ecfb986857acf4efc2873ae2b75bd'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stamped(source):
    """仅第二份诊断源添加边界时钟；不进函数、不加循环内探针。"""
    points = ['text = generate(60000)', 'records = parse(text)', 'for _ in range(4):',
              'for line in report:']
    for i, line in enumerate(points):
        marker = ('import time\n' if not i else '') + f'_t{i} = time.perf_counter()\n'
        assert source.count('\n' + line + '\n') == 1
        source = source.replace('\n' + line + '\n', '\n' + marker + line + '\n')
    return source + '\nprint("boundaries", _t0, _t1, _t2, _t3)\n'


def stages(data, start, end, package):
    (hz, enter, ready, opened, extracted, spawn, started, exited, clean, decode, read,
     create_close, write, permissions, mkdir, compressed, raw, file_bytes, calls, files,
     nodes) = struct.unpack('<21q', data)
    assert hz == 10**9 and calls > 0
    assert start <= enter <= ready <= opened <= extracted <= spawn <= started <= exited <= clean <= end
    assert [compressed, raw, file_bytes, files, nodes] == [
        package[k] for k in ('compressed', 'raw', 'file_bytes', 'files', 'nodes')]
    rest = extracted - opened - decode - read - create_close - write - permissions - mkdir
    parts = dict(entry=enter-start, setup=ready-enter, resource_open=opened-ready,
                 resource_read=read, brotli=decode, mkdir=mkdir, create_close=create_close,
                 write=write, permissions=permissions, validation_tracking_rest=rest,
                 args=spawn-extracted, spawn=started-spawn, child_wait=exited-started,
                 cleanup=clean-exited, trace_and_exit=end-clean)
    assert min(parts.values()) >= 0 and sum(parts.values()) == end-start
    return dict(parts_ns=parts, decoder_calls=calls, extract_ns=extracted-opened)


def build(cli, source, work, arm):
    src = work / ('源码 ' + arm)
    src.mkdir()
    entry = src / 'records.py'
    entry.write_bytes(source)
    root = work / ('输出 ' + arm)
    before = time.monotonic_ns()
    proc = subprocess.run([cli, entry, '--native', '--onefile', '-o', root],
                          check=True, cwd=work, capture_output=True, timeout=1200)
    build_ns = time.monotonic_ns()-before
    exe = audit_onefile_output(root, 'records')
    check_generated_entry(proc.stderr, exe)
    inner = root / 'records.dist' / 'records'
    for path in (exe, inner):
        assert not path.is_symlink() and not path.parent.is_symlink() and os.access(path, os.X_OK)
        image_header(path, 'linux-x64')
    manifest = save_manifest(inner, work / 'private-manifests', arm, 'records')
    record = dict(source_sha256=digest(entry), outer_sha256=digest(exe), inner_sha256=digest(inner),
                  manifest_sha256=digest(manifest), build_ns=build_ns, outer_bytes=exe.stat().st_size)
    direct = work / ('搬迁 目录 ' + arm) / 'records'
    outer = work / ('搬迁 单文件 ' + arm) / 'records'
    outer.parent.mkdir()
    exe.rename(outer)
    inner.parent.rename(direct.parent)
    shutil.rmtree(src)
    shutil.rmtree(root)
    assert digest(direct) == record['inner_sha256'] and digest(outer) == record['outer_sha256']
    return outer, direct, record


def sample(cmd, work, env, expected=None, *, traced=None, stats=False, clock=False):
    cwd = work / '空 目录'
    files = dict(env)
    stats_path = work / 'stats.json'
    trace_path = cwd / 'stages.bin'
    assert not stats_path.exists() and not trace_path.exists()
    if stats:
        files['RYUPY_STATS'] = str(stats_path)
    if traced:
        files['RYUPY_STAGE_TRACE'] = '1'
    with tempfile.TemporaryFile(dir=work) as out, tempfile.TemporaryFile(dir=work) as err:
        start = time.monotonic_ns()
        proc = subprocess.Popen(cmd, cwd=cwd, env=files, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
        _, status, r = os.wait4(proc.pid, 0)
        end = time.monotonic_ns()
        proc.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        err.seek(0)
        stdout, stderr = out.read(), err.read()
    assert proc.returncode == 0 and stdout and not stderr
    row = dict(wall_ns=end-start, cpu_ns=round((r.ru_utime+r.ru_stime)*1e9),
               system_ns=round(r.ru_stime*1e9), peak_kib=r.ru_maxrss, minor=r.ru_minflt,
               major=r.ru_majflt, inblock=r.ru_inblock, oublock=r.ru_oublock)
    assert row['cpu_ns'] > 0 and row['peak_kib'] > 0
    if clock:
        assert stdout.startswith(expected)
        label, *times = stdout[len(expected):].split()
        assert label == b'boundaries' and len(times) == 4
        stamps = [round(float(x)*1e9) for x in times]
        assert start <= stamps[0] < stamps[1] < stamps[2] < stamps[3] <= end
        row['work_ns'] = dict(zip(['generate', 'parse', 'summarize4'],
                                  [b-a for a, b in zip(stamps, stamps[1:])], strict=True))
    elif expected is not None:
        assert stdout == expected
    if traced:
        row.update(stages(trace_path.read_bytes(), start, end, traced))
        trace_path.unlink()
    if stats:
        data = json.loads(stats_path.read_bytes())
        assert data['jit_methods'] == 0 and data['alloc_bytes'] > 0 and data['main_ms'] > 0
        row['runtime'] = {k: data[k] for k in ('main_ms','alloc_bytes','gc0','gc1','gc2','gc_pause_ms','heap_bytes','jit_methods')}
        stats_path.unlink()
    assert not stats_path.exists() and not list(cwd.iterdir()) and not list(Path(env['TMPDIR']).iterdir())
    return row, stdout

def spread(values):
    decile = quantiles(values, n=10, method='inclusive')
    return dict(p10=decile[0], median=median(values), p90=decile[-1])


def pair(rows, left, right):
    result = {}
    for key in ('wall_ns', 'cpu_ns'):
        a, b = [r[left][key] for r in rows], [r[right][key] for r in rows]
        ratios = [y/x for x, y in zip(a, b)]
        result[key] = dict(ratio=spread(ratios), delta=spread([y-x for x, y in zip(a, b)]),
                           by_first={k: median(v for r, v in zip(rows, ratios)
                                     if r['order'].index(k) < r['order'].index(other))
                                     for k, other in ((left, right), (right, left))})
    return result


def run(cli, work, out):
    src = ROOT / 'tests/benchmarks/records.py'
    assert digest(src) == ORIGINAL
    report = dict(schema=1, seed=SEED, revision=os.environ['STOCK_REVISION'],
                  harness_revision=os.environ['GITHUB_SHA'],
                  python_sha256=digest(Path(sys.executable)), cli_sha256=digest(cli))
    stock, direct, report['build'] = build(cli, src.read_bytes(), work, 'stock')
    assert report['build']['source_sha256'] == ORIGINAL
    probe = work / '诊断 外壳' / 'records'
    package = republish(ROOT / 'runtime/RyuPy.OneFile', direct.parent, stock, work / '镜像', probe)
    report['archive'] = package
    report['probe_sha256'] = digest(probe)
    tmp = work / '解包'
    tmp.mkdir()
    (work / '空 目录').mkdir()
    env = dict(PATH='/nonexistent', HOME=str(work), TMPDIR=str(tmp), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
    cp = [sys.executable, '-B', str(src)]
    first, stdout = sample(cp, work, env)
    assert len(stdout.splitlines()) == 8
    report['oracle_sha256'] = sha256(stdout).hexdigest()
    assert report['oracle_sha256'] == '60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde'
    cmd = dict(C=cp, D=[direct], S=[stock], I=[probe], T=[probe], G=[direct], H=[stock])

    def one(a):
        return sample(cmd[a], work, env, stdout, traced=package if a == 'T' else None,
                      clock=a in 'XY', stats=a in 'GH')[0]

    def collect(order):
        return dict(order=order, **{a: one(a) for a in order})

    def checkpoint():
        out.write_text(json.dumps(report, indent=2))

    report['first_unscored'] = dict(C=first, D=one('D'), S=one('S'))
    orders = [''.join(p) for p in permutations('CDS')] * 5
    random.Random(SEED).shuffle(orders)
    rows = report['primary'] = [collect(o) for o in orders]
    report['levels'] = {a: {key: spread([r[a][key] for r in rows]) for key in rows[0][a]}
                        for a in 'CDS'}
    report['paired'] = {x+y: pair(rows, x, y) for x, y in ('CD','DS','CS')}
    print('真实产物外部计时 C=CP D=原内层 S=原外壳', report['paired'], flush=True)
    checkpoint()

    report['probe_unscored'] = collect('IT')
    rows = report['launcher'] = [collect(o) for o in schedule()]
    report['calibration'] = {x+y: pair(rows, x, y) for x, y in ('SI','IT','ST','DS')}
    report['parts_ns'] = {key: spread([r['T']['parts_ns'][key] for r in rows])
                          for key in rows[0]['T']['parts_ns']}
    print('探针分解，不等于原版逐项时间', report['parts_ns'], flush=True)
    checkpoint()

    # G/H 统计只覆盖内层，先单独留证。
    report['stats_unscored'] = collect('GH')
    rows = report['stats'] = [collect(order.translate(str.maketrans('IT','GH')))
                              for order in list(schedule())[:8]]
    report['stats_control'] = {x+y: pair(rows, x, y) for x, y in ('DG','SH')}
    report['runtime'] = {a: {key: spread([r[a]['runtime'][key] for r in rows])
                             for key in rows[0][a]['runtime']} for a in 'GH'}
    checkpoint()

    # X/Y 在副本中仅增加四个单调时钟及输出尾行，不计入原版对照。
    source = stamped(src.read_text())
    _, marked, report['marked_build'] = build(cli, source.encode(), work, 'clock')
    cp_copy = work / 'records.py'
    cp_copy.write_text(source)
    cmd.update(X=[sys.executable, '-B', str(cp_copy)], Y=[marked])
    report['diagnostic_unscored'] = collect('XY')
    rows = report['diagnostic'] = []
    for order in list(schedule())[:12]:
        rows.append(collect(order.translate(str.maketrans('DSIT', 'CDXY'))))
    report['clock_control'] = {x+y: pair(rows, x, y) for x, y in ('CX', 'DY', 'XY')}
    report['work_ns'] = {key: {a: spread([r[a]['work_ns'][key] for r in rows]) for a in 'XY'}
                         for key in rows[0]['X']['work_ns']}
    report['phase_delta_ns'] = {key: spread([r['Y']['work_ns'][key]-r['X']['work_ns'][key]
                                              for r in rows]) for key in report['work_ns']}
    assert digest(src) == ORIGINAL and digest(cli) == report['cli_sha256']
    assert digest(direct) == report['build']['inner_sha256'] and digest(stock) == report['build']['outer_sha256']
    assert digest(probe) == report['probe_sha256']
    print('独立阶段副本 Y-X', report['phase_delta_ns'], '统计', report['runtime'], flush=True)
    report['complete'] = True
    checkpoint()


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    cli = Path(sys.argv[1]).resolve(strict=True)
    out = Path(sys.argv[2]).resolve()
    assert not out.exists() and not out.is_relative_to(ROOT) and 'RYUPY_RUNTIME_DIR' not in os.environ
    with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as folder:
        run(cli, Path(folder), out)

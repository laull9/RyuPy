"""真实 CLI 联合选项与同构建四个重封臂；从创建进程到首字节/退出分别计时。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from products import SOURCE, PIN, ROOT, digest, products
from benchlib import measure
from benchlib.artifact import host_rid
from onnx_cpu.report_pair import summarize

SEED = 49047633807
ARMS = 'CDABEFK'
ORACLE = '60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde'


def schedule():
    # 奇数 Williams 方阵加逆序；每 14 组内每一臂各位置两次、相邻有向对各两次。
    rng = random.Random(SEED)
    for _ in range(2):
        arms = list(ARMS)
        rng.shuffle(arms)
        rows = [''.join(arms[(i+j) % 7] for j in (0,1,6,2,5,3,4)) for i in range(7)]
        rows = rows + [r[::-1] for r in rows]
        rng.shuffle(rows)
        yield from rows


def sample(cmd, cwd, env):
    assert not list(cwd.iterdir()) and not list(Path(env['TMPDIR']).iterdir())
    with tempfile.TemporaryFile() as err:
        start = time.monotonic_ns()
        proc = subprocess.Popen(cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL, bufsize=0,
                                stdout=subprocess.PIPE, stderr=err)
        with proc.stdout as pipe:
            first = pipe.read(1)
            seen = time.monotonic_ns()
            output = first + pipe.read()
        _, status, r = os.wait4(proc.pid, 0)
        end = time.monotonic_ns()
        proc.returncode = os.waitstatus_to_exitcode(status)
        err.seek(0)
        assert proc.returncode == 0 and not err.read()
    assert first and sha256(output).hexdigest() == ORACLE
    assert not list(cwd.iterdir()) and not list(Path(env['TMPDIR']).iterdir())
    assert r.ru_maxrss > 0 and r.ru_utime+r.ru_stime > 0
    return dict(first_byte_ns=seen-start, exit_ns=end-start, cpu_ns=round((r.ru_utime+r.ru_stime)*1e9),
                system_ns=round(r.ru_stime*1e9), peak_kib=r.ru_maxrss, writes=r.ru_oublock,
                reads=r.ru_inblock, major=r.ru_majflt, minor=r.ru_minflt)


def contrast(rows, left, right):
    pairs = [dict(A=r[left], B=r[right], order='AB' if r['order'].index(left) <
                  r['order'].index(right) else 'BA') for r in rows]
    result = {}
    for k in ('exit_ns','cpu_ns','first_byte_ns'):
        result[k] = dict(summarize(pairs, k), delta_ns=median(r['B'][k]-r['A'][k] for r in pairs))
    return result


def run(cli, work, out):
    frozen = digest(cli)
    dest, builds = products(cli, work)
    report = dict(schema=1, seed=SEED, stock=os.environ['STOCK_REVISION'], harness=os.environ['GITHUB_SHA'],
                  source=PIN, cli=frozen, cp_version=sys.version.split()[0], python=digest(Path(sys.executable)), oracle=ORACLE,
                  builds=builds, roles=dict(C='CP', D='inner', A='Optimal full', B='q6 full',
                                           E='Optimal detached', F='q6 detached', K='CLI q6 detached'),
                  first='parent reads first output byte after main workload, not decoder readiness')
    out.write_text(json.dumps(report, indent=2))
    tmp, cwd = work / '临时', work / '空 目录'
    tmp.mkdir()
    cwd.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(work), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    cmd = {a: [p] for a, p in dest.items()}
    cmd['C'] = [sys.executable, '-B', str(SOURCE)]

    def collect(order):
        return dict(order=order, **{a: sample(cmd[a], cwd, env) for a in order})

    report['first_unscored'] = collect(ARMS)
    rows = report['rows'] = [collect(order) for order in schedule()]
    report['levels'] = {a: {k: median(r[a][k] for r in rows) for k in rows[0][a]} for a in ARMS}
    report['contrasts'] = {x+y: contrast(rows, x, y) for x,y in
                           ('FK','CD','CK','DA','DK','AB','EF','AE','BF','AF','AK')}
    # AF 为同控制框架两因素联合作用；FK 是相同归档的重新发布校准。
    report['interaction_ns'] = {k: median((r['F'][k]-r['E'][k])-(r['B'][k]-r['A'][k])
                                         for r in rows) for k in ('cpu_ns','exit_ns','first_byte_ns')}
    assert digest(cli) == frozen and digest(SOURCE) == PIN
    for a, p in dest.items():
        assert digest(p) == builds['images'][a]['sha256']
    report['complete'] = True
    out.write_text(json.dumps(report, indent=2))
    print('未插桩新进程中位数', report['levels'])
    for name, entry in report['contrasts'].items():
        print(name, '退出 / 整程 CPU 配对差 ns', entry['exit_ns']['delta_ns'], entry['cpu_ns']['delta_ns'])


if __name__ == '__main__':
    assert __debug__ and host_rid() == 'linux-x64' and sys.version_info[:3] == (3, 12, 13)
    cli = Path(sys.argv[1]).resolve(strict=True)
    out = Path(sys.argv[2]).resolve()
    assert not out.exists() and not out.is_relative_to(ROOT) and 'RYUPY_RUNTIME_DIR' not in os.environ
    with tempfile.TemporaryDirectory(dir=measure.get_safe_external_dir(ROOT)) as folder:
        run(cli, Path(folder), out)

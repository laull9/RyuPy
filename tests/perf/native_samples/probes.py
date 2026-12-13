"""只分析启动的指定程序；不改权限，不共享采样文件或环境。CPU 与 Ir 的量纲分开。"""
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def compact(counts):
    # SDK 符号可很长；报告不保留源文件路径、参数或绝对地址。
    def label(s):
        if '/' in s or '\\' in s or len(s) > 220:
            return 'opaque:' + sha256(s.encode()).hexdigest()[:16]
        return s
    return [[label(k), v] for k, v in counts.most_common(80)]


def clock_table(table):
    own, inclusive = Counter(), Counter()
    for row in csv.reader(table.splitlines(), delimiter='|'):
        if len(row) != 5 or not re.fullmatch(r'\d+(?:\.\d*)?', row[0].strip()):
            continue
        name = row[-1].strip()
        own[name] += round(float(row[0]) * 1e6)
        inclusive[name] += round(float(row[2]) * 1e6)
    total = own.pop('<Total>', 0)
    inclusive.pop('<Total>', None)
    if total < 50_000 or abs(sum(own.values()) - total) > total / 10:
        raise ValueError('clock-coverage')
    return total, own, inclusive


def instructions(table):
    # Callgrind costs：calls 后的下一成本行是被调者包含量，不能再加为自身量。
    own, calls = Counter(), Counter()
    total = name = callee = None
    fields = 1
    events = False
    edge = False
    for line in table.splitlines():
        if line.startswith('events:'):
            events = True
            if line.split()[1:] != ['Ir']:
                raise ValueError('events')
        elif line.startswith('positions:'):
            fields = len(line.split()) - 1
        elif line.startswith('fn='):
            name = line[3:]
        elif line.startswith('cfn='):
            callee = line[4:]
        elif line.startswith('calls='):
            if not callee or not name:
                raise ValueError('calls')
            calls[name + ' -> ' + callee] += int(line[6:].split()[0])
            edge = True
        elif line.startswith('totals:'):
            total = int(line.split()[1])
        elif line.startswith(('jump=', 'jcnd=')):
            edge = True
        elif line and line[0] in '0123456789+-*':
            if not edge:
                if not fields or not name or re.match(r'^\(\d+\)', name):
                    raise ValueError('format')
                row = line.split()
                if len(row) != fields + 1:
                    raise ValueError('cost')
                own[name] += int(row[-1])
            edge = False
    if not events or edge or not total or sum(own.values()) != total:
        raise ValueError('Ir-coverage')
    return total, own, calls


def command(argv, root, timeout=90):
    env = dict(HOME=str(root), PATH='/usr/bin:/bin', LC_ALL='C', TMPDIR=str(root),
               DEBUGINFOD_URLS='', PYTHONNOUSERSITE='1', PYTHONHASHSEED='0')
    result = subprocess.run(argv, cwd=root, env=env, timeout=timeout, capture_output=True,
                            stdin=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError('tool-exit-' + str(result.returncode))
    return result


def checked_clock_output(stdout, exp, expected):
    # GNU 工具在目标输出前可能写一行带本次实验路径和子进程号的固定提示。
    if stdout == expected:
        return
    prefix, _, tail = stdout.partition(b'\n')
    pattern = rb'Creating experiment directory ' + re.escape(bytes(exp)) + rb' \(Process ID: [0-9]+\) \.\.\.'
    if tail != expected or not re.fullmatch(pattern, prefix):
        raise ValueError('clock-stdout')


def sample_clock(exe, expected, root, rounds):
    own, inc = Counter(), Counter()
    totals = []
    leaves = []
    for i in range(rounds):
        exp = root / f'run{i}.er'
        result = command(['gprofng', 'collect', 'app', '-a', 'off', '-F', 'off',
                          '-p', '1', '-o', exp, exe], root)
        checked_clock_output(result.stdout, exp, expected)
        prefix = ['gprofng', 'display', 'text']
        header = command(prefix + ['-header', exp], root).stdout
        if b'Collector Warning' in header or b'No errors' not in header:
            raise ValueError('clock-warning')
        data = command(prefix + ['-printmode', '|', '-name', 'mangled', '-functions', exp], root)
        total, x, y = clock_table(data.stdout.decode('utf-8', errors='replace'))
        totals.append(total)
        leaves.append(compact(x))
        own.update(x)
        inc.update(y)
    return dict(cpu_us=sum(totals), per_run_us=totals, per_run_self_us=leaves,
                exclusive_us=compact(own), inclusive_us=compact(inc))


def sample_ir(exe, expected, root, scope):
    output = root / 'costs'
    cmd = ['valgrind', '--tool=callgrind', '--quiet', '--trace-children=no',
           '--compress-strings=no', '--compress-pos=no', '--read-inline-info=no',
           '--callgrind-out-file=' + str(output)]
    if scope:
        cmd.extend(['--collect-atstart=no', '--toggle-collect=' + scope])
    proc = command(cmd + [exe], root, timeout=360)
    if proc.stdout != expected:
        raise ValueError('ir-stdout')
    if output.stat().st_size > 128 << 20:
        raise ValueError('file-limit')
    total, own, calls = instructions(output.read_text(errors='replace'))
    if scope and own[scope] == 0:
        raise ValueError('scope-not-entered')
    return dict(scope=scope or 'whole', ir=total, own_ir=compact(own), calls=compact(calls))


def attempt(base, task, *args):
    # 失败不能被解释成零开销或零调用；能力不足只记有限原因，不记录进程环境。
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        try:
            return task(*args[:2], Path(tmp), *args[2:])
        except (subprocess.TimeoutExpired, OSError, ValueError) as error:
            reason = str(error) if type(error) is ValueError else type(error).__name__
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', reason):
                reason = 'unsupported-format'
            return dict(unavailable=reason)


def calibrate(base, tool, probe):
    exe, expected = base / 'control', b'4049999955000000\n'
    if not shutil.which(tool):
        return dict(unavailable='not-installed')
    p = command([tool, '--version'], base)
    version = (p.stdout or p.stderr).decode().splitlines()[0]
    row = attempt(base, probe, exe, expected, 1 if tool == 'gprofng' else 'bench_summarize')
    if 'unavailable' not in row:
        k, total = ('exclusive_us', 'cpu_us') if tool == 'gprofng' else ('own_ir', 'ir')
        own = dict(row[k])
        if own.get('count_work', 0) < row[total] * 0.25:
            return dict(unavailable='positive-control')
        if tool == 'valgrind' and own.get('outside', 0):
            return dict(unavailable='negative-control')
    return dict(version=version, **row)

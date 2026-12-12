"""小型真实纯原生单文件对照；计到首行和退出，不把它当 ORT 推理。"""
import os
import select
import shutil
import subprocess
import time
import sys

from ..report_pair import orders, SEED, summarize
from .pack import publish


def sample(exe, root, expected):
    root.mkdir()
    temp = root / '独占临时'
    temp.mkdir()
    env = dict(PATH='', LC_ALL='C.UTF-8', TMPDIR=str(temp), HOME=str(root))
    start = time.perf_counter_ns()
    with subprocess.Popen([exe], cwd=root, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0) as p:
        try:
            line = b''
            while b'\n' not in line:
                assert len(line) < 32 and select.select([p.stdout], [], [], 30)[0]
                block = os.read(p.stdout.fileno(), 128)
                assert block, '未收到固定输出'
                line += block
            first = time.perf_counter_ns()
            out, err = p.communicate(timeout=30)
            end = time.perf_counter_ns()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
    assert (p.returncode, line + out, err) == (0, expected, b'') and not any(temp.iterdir())
    return dict(first_ns=first-start, exit_ns=end-start)


def measure(api, exe, root, expected, variant=None):
    startup = {}
    rows = []
    with api.readonly(exe['A'].parent), api.readonly(exe['B'].parent):
        for i, order in enumerate(['AB', 'BA', *orders(SEED)]):
            row = {'order': order}
            for a in order:
                row[a] = sample(exe[a], root / f'{i}-{a}', expected)
                if variant and i == 0:
                    startup[a] = row[a]
            if i >= 2:
                rows.append(row)
    result = dict(rows=rows, paired={k: summarize(rows, k) for k in ('first_ns', 'exit_ns')})
    if variant:
        result['first_launch_AB'] = startup  # 进程首次运行；不是清空页缓存的冷盘
    return result


def run(api, cli, root, env, variant=None):
    root.mkdir()
    inputs = root / 'inputs'
    inputs.mkdir()
    entry, out = inputs / 'app.py', inputs / 'out'
    entry.write_text('print(101, flush=True)\n')
    cp = api.checked(api.execute([sys.executable, '-IBS', entry], cwd=root, env=env), '小程序 CPython')
    assert not cp.stderr and cp.stdout
    options = ['--onefile-compression', 'balanced'] if variant else []
    api.checked(api.execute([cli, '--native', 'build', entry, '--onefile', *options, '-o', out],
                            cwd=root, env=env, timeout=1200), '小程序单文件')
    exe = {a: root / a / 'app' for a in 'AB'}
    exe['A'].parent.mkdir()
    shutil.copy2(api.audit_onefile_output(out, 'app'), exe['A'])
    stats = publish(api.ROOT / 'runtime/RyuPy.OneFile', out / 'app.dist', exe['A'], root / 'mirror', exe['B'], variant)
    shutil.rmtree(inputs)
    return dict(archive=stats, **measure(api, exe, root, cp.stdout, variant))

"""独立 Linux 内存校准，不改原有计时路径。只在独立新进程比较相同命令的两层 wait4。"""
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PIN = '4827c7745ff004a2d21d55c44db13a792d6ecfb986857acf4efc2873ae2b75bd'
ORACLE = '60e4cff2d7dbcbf30355ddac331fa0e98c021047bbcc2d23135bad7af5512fde'


def observe(cmd, cwd, env):
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL, bufsize=0,
                                stdout=subprocess.PIPE, stderr=err)
        with proc.stdout as pipe:
            output = pipe.read(1) + pipe.read()
        _, status, r = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
        err.seek(0)
        assert proc.returncode == 0 and not err.read()
    return output, r.ru_maxrss


def creation(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    call, = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Attribute) and n.func.attr == 'Popen']
    return ast.dump(call)


def control(size, root):
    assert size in (0, 128)
    load = bytearray(size * 1024**2)
    for i in range(0, len(load), 4096):
        load[i] = 41
    scratch = root / str(size)
    scratch.mkdir()
    tmp, cwd = scratch / '临时', scratch / '空 目录'
    tmp.mkdir()
    cwd.mkdir()
    env = dict(PATH='/nonexistent', TMPDIR=str(tmp), HOME=str(scratch), LC_ALL='C.UTF-8',
               PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    source = HERE.parents[1] / 'benchmarks/records.py'
    assert sha256(source.read_bytes()).hexdigest() == PIN
    report = {}
    for name in ('noop', 'small', 'large', 'tree', 'cp'):
        cmd = ([sys.executable, '-B', str(source)] if name == 'cp'
               else [root / 'target', name])
        rows = report[name] = []
        for i in range(3):
            receipt = scratch / f'{name}-{i}'
            output, direct = observe(cmd, cwd, env)
            wrapped, outer = observe([root / 'lean', receipt, *cmd], cwd, env)
            assert wrapped == output
            assert (sha256(output).hexdigest() == ORACLE if name == 'cp' else not output)
            assert not list(cwd.iterdir()) and not list(tmp.iterdir())
            rows.append(dict(direct=direct, outer=outer, inner=int(receipt.read_text())))
    assert not size or (load[0] == load[-4096] == 41)
    print(json.dumps(report))


def verify(light, heavy):
    # 仅在这一组控制成立时才认为当地内核/CPython 显示了采样器污染。
    for results in (light, heavy):
        for name, mib in [('noop', 0), ('small', 16), ('large', 64), ('tree', 64)]:
            assert all(abs(r['inner'] - mib * 1024) < 4096 for r in results[name]), name
        assert all(r['inner'] > 4096 for r in results['cp'])
    for name in light:
        xs, ys = light[name], heavy[name]
        assert len(xs) == len(ys) == 3
        for key in ('direct', 'outer'):
            assert min(r[key] for r in ys) - max(r[key] for r in xs) > 48 * 1024
        values = [r['inner'] for r in xs + ys]
        assert max(values) - min(values) < 4096
    assert min(r['direct'] for r in heavy['noop']) > 120 * 1024


def main():
    assert creation(HERE / 'calibrate.py') == creation(HERE.parent / 'records_pack/timing.py')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        for name, binary in [('lean_wait.c', 'lean'), ('touched.c', 'target')]:
            subprocess.run(['cc', '-O2', '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                            HERE / name, '-o', root / binary], check=True, timeout=30)
        data = [json.loads(subprocess.check_output([sys.executable, '-IB', HERE / 'calibrate.py',
                                                  str(mb), root], timeout=60)) for mb in (0, 128)]
        # 失败目标和不存在的目标不能留下可信记录。
        receipt = root / 'invalid'
        for path, mode in [('target', 'bad'), ('missing', 'bad'), ('target', 'killed')]:
            result = subprocess.run([root / 'lean', receipt, root / path, mode], timeout=5)
            assert result.returncode == 4 and not receipt.exists()
        print(json.dumps(dict(python=sys.version.split()[0], kernel=os.uname().release,
                              unit='KiB', light=data[0], heavy=data[1]), sort_keys=True))
        verify(*data)


if __name__ == '__main__':
    if not __debug__ or sys.platform != 'linux' or os.uname().machine != 'x86_64':
        raise SystemExit('需要 Linux x64 及开启断言的解释器')
    if sys.version_info[:3] != (3, 12, 13) or sys.implementation.name != 'cpython':
        raise SystemExit('需要 CPython 3.12.13')
    if len(sys.argv) == 1:
        main()
    else:
        control(int(sys.argv[1]), Path(sys.argv[2]))

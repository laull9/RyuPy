"""只读 GDB 文件加载：不附加、不启动被调程序、不下载符号、不采集实时栈。"""
from pathlib import Path
import json
import os
import select
import shutil
import subprocess
import tempfile

from .archive import identity
from ..report_pair import same

# 借 GDB Python 接口读取符号文件归属与精确地址的行号，不解析带本机路径的提示文本。
READ = """
import gdb, json, os
assert gdb.parameter('debuginfod enabled') in (False, 'off')
assert os.path.samefile(gdb.parameter('debug-file-directory'), '.')
assert not gdb.parameter('auto-load python-scripts') and not gdb.parameter('auto-load gdb-scripts')
objects = gdb.objfiles()
expected = os.environ['PRIVATE_DEBUG']
sal = gdb.find_pc_line(int(os.environ['PRIVATE_ADDRESS'], 16))
print('GDB-CHECK ' + json.dumps(dict(
    objects=len(objects),
    image=any(os.path.samefile(o.filename, os.environ['PRIVATE_IMAGE']) for o in objects),
    linked=any(os.path.exists(expected) and os.path.samefile(o.filename, expected)
               and o.owner is not None for o in objects),
    program=bool(sal.symtab and os.path.basename(sal.symtab.filename) == 'Program.cs'),
    line=sal.line if sal.symtab else None)))
"""


def inspect_file(app, export, alternate, proof, work):
    build_id = proof['build_id']
    assert identity(app) == build_id and identity(alternate) != build_id
    expected = export / proof['debuglink']
    assert identity(expected) == build_id
    same(app, export / 'app')
    assert not os.path.lexists(app.parent / proof['debuglink'])
    assert not os.path.lexists(app.parent / '.debug' / proof['debuglink'])
    debugger = shutil.which('gdb')
    assert debugger
    report = {}
    for mode, source in [('empty', None), ('wrong', alternate), ('matched', expected)]:
        with tempfile.TemporaryDirectory(prefix='gdb-control-', dir=work) as temp:
            root = Path(temp).resolve()
            linked = root / '.build-id' / build_id[:2] / (build_id[2:] + '.debug')
            linked.parent.mkdir(parents=True)
            if source:
                os.link(source, linked)
            run = subprocess.run([debugger, '-q', '-nx', '-nh', '-batch',
                                  '-iex', 'set auto-load off', '-iex', 'set debuginfod enabled off',
                                  '-iex', 'set debug-file-directory .', '--se=' + str(app),
                                  '-ex', 'python exec(' + repr(READ) + ')'],
                                 cwd=root, timeout=90, capture_output=True, text=True,
                                 env=dict(PATH='/usr/bin:/bin', HOME=temp, LC_ALL='C.UTF-8',
                                          DEBUGINFOD_URLS='', PRIVATE_IMAGE=str(app),
                                          PRIVATE_DEBUG=str(linked), PRIVATE_ADDRESS=proof['address']))
            # 不上传本机绝对路径、调试套件或 GDB 原始输出。
            assert run.returncode == 0, (mode, run.returncode)
            row, = [json.loads(line[10:]) for line in run.stdout.splitlines() if line.startswith('GDB-CHECK ')]
            assert row['image'] and row['linked'] == (mode == 'matched'), (mode, row)
            if mode == 'matched':
                assert row['program'] and row['line'] == 1, row
            else:
                assert not row['program'] and row['line'] is None and row['objects'] == 1, row
            report[mode] = row
    return report


def probe(api, moved, work, env, oracle, export, reference, proof):
    cwd, temp, child = api.launch(work, env, 'onefile', 'symbol-gdb')
    alternate, = reference.glob('RyuPyAotHost_*.dbg')
    assert identity(reference.parent / 'app') == identity(alternate)
    command = [moved, 'pause', '8']
    with subprocess.Popen(command, cwd=cwd, env=child, stdin=subprocess.PIPE, bufsize=0,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        try:
            assert select.select([p.stdout], [], [], 90)[0]
            model = Path(p.stdout.readline().decode().strip())
            assert model.is_relative_to(temp) and model.name == api.MODEL
            app = model.parents[2] / 'app'
            assert app.resolve(strict=True) == app and app.is_relative_to(temp)
            report = inspect_file(app, export, alternate, proof, work)
            same(app, export / 'app')
        finally:
            if p.poll() is None:
                try:
                    out, err = p.communicate(input=b'\n', timeout=90)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=10)
                    raise
            else:
                raise AssertionError('暂停期间应用异常退出')
    api.validate_inference(subprocess.CompletedProcess(command, p.returncode, out, err),
                           cwd, temp, [moved], work, 'onefile', 'pause', oracle)
    assert not any(temp.iterdir())
    return report

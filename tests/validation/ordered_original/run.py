"""只读原版 pyparsing。默认 JIT、CPython 动态对照和私有 HIR 阶段分别记录，不晋升项目。"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TEMP = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
BASE = TEMP / 'ordered-default'
STORE = TEMP / 'ordered-original-store'
E = TEMP / 'ordered-evidence'
ENTRY = BASE / 'tests/projects/entries/pyparsing_sample.py'
DIST = STORE / '_dist/pyparsing-3.1.2.tar.gz'
PACKAGE = STORE / 'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing'
DIGEST = 'a1bac0ce561155ecc3ed78ca94d3c9378656ad4c94c1270de543f621420f94ad'
ENTRY_HASH = 'a8a097e28016d41efe5aca02b8a62615dee5da648b3f7a06119363c9ea121584'
DEFAULT = 'c6f3390a9f1c892c0bca032a06eb42a40679c911'
CASE = 'ordered_sibling_tests::original::original_graph_is_read_only'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(file):
    need(file.resolve(strict=True) == file.absolute() and file.is_file(), ('非原始路径', file))
    return sha256(file.read_bytes()).hexdigest()


def baseline():
    def git(*args):
        return subprocess.check_output(['git', '-C', BASE, *args], text=True).strip()

    need(BASE.resolve() == BASE and (BASE / '.git').is_file() and git('rev-parse', 'HEAD') == DEFAULT
         and git('rev-parse', '--abbrev-ref', 'HEAD') == 'HEAD' and not git('status', '--porcelain', '--ignored'),
         '非干净的默认候选')
    need(sha(ENTRY) == ENTRY_HASH and sha(DIST) == DIGEST, '入口或发行归档漂移')
    need(sha(Path('tests/projects/entries/pyparsing_sample.py')) == ENTRY_HASH, '私有图入口不同')
    _, rows = gate.load_inputs(BASE)
    row, = [r for r in rows if r['id'] == 'pyparsing']
    need((row['pypi'], row['version'], row['deps'], row['entry']) ==
         ('pyparsing', '3.1.2', '-', 'entries/pyparsing_sample.py'), '清单不同')
    receipt, paths = gate.audit_sources(BASE, STORE, [row])
    need(paths == [str(PACKAGE.parent)] and len(receipt['pyparsing==3.1.2']['files']) == 166, '原图不全')
    return receipt


def prepare():
    row, = [s.split('\t') for s in (BASE / 'tests/projects/lock.tsv').read_text().splitlines()
            if s.startswith('pyparsing\t')]
    need(row[:4] == ['pyparsing', '3.1.2', DIST.name, DIGEST]
         and row[4].startswith('https://files.pythonhosted.org/packages/'), '非锁定发行归档')
    import fetch_projects
    STORE.mkdir()
    DIST.parent.mkdir()
    need(fetch_projects.download(row[4], DIST) == DIGEST and sha(DIST) == DIGEST, '归档校验失败')
    fetch_projects.extract(DIST, STORE / 'pyparsing-3.1.2')
    receipt = baseline()
    (E / 'sources.json').write_text(json.dumps(receipt, sort_keys=True))
    print('完整发行归档与入口', DIGEST, ENTRY_HASH)


def reference():
    rows = []
    for v, path in [('3.12.13', 'cp'), ('3.9.25', 'older')]:
        result = subprocess.run([TEMP / path / 'bin/python', '-IBS', HERE / 'oracle.py', DIST, ENTRY],
                                check=True, capture_output=True, timeout=60)
        need(not result.stderr, result.stderr)
        (E / f'cp-{v}.json').write_bytes(result.stdout)
        data = json.loads(result.stdout)
        need(data.pop('python') == v, 'CPython 版本不符')
        rows.append(data)
    need(rows[0] == rows[1], '原版不同 CPython 键序或对象来源差异')
    print('真实入口和四处不同对象覆盖、十条实际星号', rows[0]['conflicts'])


def default_jit():
    runner = Path(os.environ['CARGO_TARGET_DIR']) / 'debug/projects'
    runtime, = (TEMP / 'ordered-runtime/bin').rglob('RyuPy.Runtime.dll')
    python = (TEMP / 'cp/bin/python').resolve(strict=True)
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    target = E / 'default'
    tools = {p: sha(p) for p in (runner, runtime, python, dotnet)}
    env = {key: os.environ[key] for key in ('PATH', 'HOME', 'USER', 'DOTNET_ROOT', 'TMPDIR') if key in os.environ}
    env.update(PYTHON=str(python), PYTHONDONTWRITEBYTECODE='1', PYTHONHASHSEED='0',
               PYTHON_COLORS='0', NO_COLOR='1', DOTNET=str(dotnet), RYUPY_RUNTIME_DIR=str(runtime.parent))
    run_id = os.environ['GITHUB_RUN_ID'] + '-' + os.environ['GITHUB_RUN_ATTEMPT']
    gate.run_process([runner, '--only', 'pyparsing', '--source-store', STORE,
                      '--out-dir', target, '--run-id', run_id], BASE, env, E / 'runner', 240, E)
    need(tools == {p: sha(p) for p in tools}, '测试期间工具变化')
    (E / 'default-tools.json').write_text(json.dumps({str(k): v for k, v in tools.items()}))
    row, = [json.loads(s) for s in (target / 'projects.jsonl').read_text().splitlines()]
    directory = target / 'pyparsing'
    cp = json.loads((E / 'cp-3.12.13.json').read_bytes())
    need((directory / 'cpython.stdout').read_bytes() == cp['entry'].encode() and
         not (directory / 'cpython.stderr').read_bytes(), '正常入口与带观察器的 CP 结果不同')
    diagnostic = (directory / 'compile.diagnostics.txt').read_text()
    print('默认 JIT 定向诊断，不替代完整分母', DEFAULT, row)
    need(row['id'] == 'pyparsing' and row['version'] == '3.1.2' and row['run_id'] == run_id
         and Path(row['entry']) == ENTRY and row['run_exit'] is None and (directory / 'module-environment.json').is_file()
         and row['mode'] == 'default-jit' and row['status'] == 'unsupported'
         and row['failure_kind'] == 'diagnostic' and row['detail'].startswith('[E0100] Error:')
         and 'from ... import *' in row['detail'] and row['detail'] in diagnostic,
         '原版首个拒绝变化；请检查，本门不计通过')


@contextmanager
def probe(scope):
    # 私有编译器只挂取证单测，不改任何准入。单测不接入 MIR、PE 或执行。
    scope['check_root']()
    scope['audit']()
    target = Path('crates/ryupy-driver/src/ordered_sibling_tests.rs')
    attached = target.with_name('ordered_original.rs')
    old = target.read_bytes()
    extended = old + b'\n#[path = "ordered_original.rs"]\nmod original;\n'
    need(sha256(extended).hexdigest() == '606a729f66ef1f31ad90632be2fc5866ae16b208ff4826b713232bf4aad954f1',
         '试验入口版本变化')
    data = (HERE / 'original.rs').read_bytes()
    with attached.open('xb') as f:
        f.write(data)
    try:
        target.write_bytes(extended)
        yield
    finally:
        need(target.read_bytes() == extended and attached.read_bytes() == data, '临时文件被更改')
        target.write_bytes(old)
        attached.unlink()
        scope['audit']()


def graph():
    sibling = HERE.parent / 'ordered_sibling'
    need(sha(sibling / 'overlay.py') == 'd2a964b6296133b176801cd729f9271c1ad114a7a179807c15f53513e878d1f6'
         and sha(sibling / 'check.py') == 'd8cfbd398eb9d6b56de25cf765a3fdbde656e00da64d2fbe9864e6e847fe7cef',
         '前置合同版本变化')
    scope = runpy.run_path(str(sibling / 'overlay.py'))
    with probe(scope):
        flags = ['--locked', '-p', 'ryupy-driver', '--lib', '--features', 'ordered-sibling-contract']
        proc = subprocess.run(['cargo', 'test', *flags, CASE, '--', '--exact', '--format', 'pretty'],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (E / 'original-rust.log').write_bytes(proc.stdout)
        print(proc.stdout.decode())
        proc.check_returncode()
        runpy.run_path(str(sibling / 'check.py'))['check_tests'](proc.stdout.decode(), {CASE})
        summarize(json.loads((E / 'original-graph.json').read_bytes()))
        subprocess.run(['cargo', 'clippy', *flags, '--tests', '--', '-D', 'warnings'], check=True)


def summarize(report):
    reference = json.loads((E / 'cp-3.12.13.json').read_bytes())['trace']
    expected = sorted((r['file'], r['line'], r['from']) for r in reference)
    actual = []
    print('私有 HIR，非执行权限。完整角色：', report['roles'])
    for module in report['modules']:
        for edge in module['edges']:
            source = (PACKAGE / module['file']).read_bytes()
            start, end = edge['range']
            member = edge['target'].split('.')[-1]
            need(source[start:end].decode() == f'from .{member} import *'
                 and source[:start].count(b'\n') + 1 == edge['line']
                 and edge['owner'] == module['owner'], '实际源区间不匹配')
            actual.append((module['file'], edge['line'], edge['target']))
            print('边，仅原位置签发诊断', edge)
        print(module['owner'], '普通实例 HIR 首拒绝', module['ordinary_instance_hir'][:1],
              '试验有序 HIR 首拒绝', module['ordered_instance_hir'][:1],
              '类和函数数量', module['classes'], module['functions'])
    need(sorted(actual) == expected, ('静态来源与实际 CP 位置不同', expected, actual))


def main():
    need(__debug__ and sys.version_info[:3] == (3, 12, 13), '需要原版 CPython 3.12.13')
    mode, = sys.argv[1:]
    if mode == 'prepare':
        prepare()
        reference()
        default_jit()
    elif mode == 'graph':
        graph()
    else:
        raise ValueError(mode)
    need(baseline() == json.loads((E / 'sources.json').read_bytes()), '执行期间原输入变化')


if __name__ == '__main__':
    sys.path.insert(0, str(BASE / 'tests'))
    import run_projects_gate as gate
    main()

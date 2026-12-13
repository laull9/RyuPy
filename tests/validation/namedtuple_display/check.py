"""隔离试验，不证明整包 pyparsing。命令、退出码、标准输出与错误原样留存。"""
import argparse
from hashlib import sha256
import json
import mmap
import os
from pathlib import Path
import runpy
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE.parent / 'namedtuple_prefix/check.py'))
invoke, check, same, digest = [BASE[k] for k in ('invoke', 'check', 'same', 'digest')]
KINDS = ('ordinary', 'display', 'writer', 'typed_writer', 'pyparsing')
WRITER_CP = b'identity True\nwrite True Text\nwrite False str\nreceiver True\n'
WRITER_NATIVE = b'identity True\nwrite False str\nwrite False str\nreceiver unavailable\n'
RESULTS = {
    'ordinary': """ordinary 普通 display [display]
plain Plain(x=12) Plain(x=12) [Plain(x=12)]
""".encode(),
    'display': """fresh []
metadata True True True
bound True
identity True True True
target 原样 [原样] ['s', 'r', 's', 's', 'r']
base True True True
display R18 R18 R18 S19 Readable(x=19)
order ['s', 'r', 's', 's', 'r', 'r', 'show', 'show', 'show']
direct 11 11 11
bad __str__ returned non-string (type int)
bad __repr__ returned non-string (type int)
bad __str__ returned non-string (type int)
none __str__ returned non-string (type NoneType)
marker True
""".encode(),
    'writer': WRITER_CP, 'typed_writer': WRITER_CP,
    'pyparsing': b'property 3.1.2rc4\n',
}


def sources(root, args):
    # 整个 115 行前缀保持原字节：这是预期失败，不得因显示槽实验先执行 getter。
    BASE['PREV']['original'](args, root)
    tar = args.archive or root / '_dist/pyparsing-3.1.2.tar.gz'
    path = tar.parent.parent / 'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing/__init__.py'
    check(digest(path) == BASE['RAW'], '原包输入')
    header = b''.join(path.read_bytes().splitlines(keepends=True)[:115])
    check(sha256(header).hexdigest() == BASE['PREFIXES'][115], '原包前缀')
    if not args.archive:
        shutil.rmtree(root / 'pyparsing-3.1.2')
        shutil.rmtree(root / '_dist')
    app = root / 'app'
    app.mkdir()
    for name in ('ordinary', 'display', 'writer', 'entry'):
        shutil.copyfile(HERE / (name + '.py'), app / (name + '.py'))
    writer = (app / 'writer.py').read_text()
    check(writer.count('class Row:') == writer.count('row = Row()') == 1, 'writer')
    (app / 'typed_writer.py').write_text(writer.replace('class Row:', 'class Row(NamedTuple):\n    x: int')
                                        .replace('row = Row()', 'row = Row(1)'))
    (app / 'pyparsing').mkdir()
    (app / 'pyparsing/__init__.py').write_bytes(header)
    for key in KINDS:
        text = 'import ' + key + '\n'
        if key == 'pyparsing':
            text += "print('property', pyparsing.version_info(3, 1, 2, 'candidate', 4).__version__)\n"
        (app / ('run_' + key + '.py')).write_text(text)
    return app


def files(app):
    return {str(f.relative_to(app)): digest(f) for f in app.rglob('*.py')}


def observe(rows, tag, result, kind, stock):
    slot = '__version__' if kind == 'pyparsing' else '__str__' if stock and kind in ('display', 'typed_writer') else None
    outcome = 'unexpected'
    if slot:
        lines = result.stderr.decode(errors='replace').splitlines()
        source = '__init__.py' if kind == 'pyparsing' else kind + '.py'
        line = {'pyparsing': 99, 'display': 15, 'typed_writer': 13}[kind]
        if (result.returncode == 1 and not result.stdout and len(lines) >= 3
                and lines[0] == 'Traceback (most recent call last):'
                and lines[-2] == f'  File "{source}", line {line}, in <module>'
                and lines[-1] == f'NotImplementedError: NamedTuple class slot {slot} is not supported'):
            outcome = 'expected-reject:' + slot
    elif result.returncode == 0 and not result.stderr:
        if kind in ('writer', 'typed_writer') and result.stdout == WRITER_NATIVE:
            outcome = 'known-gap:custom-writer-and-bound-self'
        elif kind not in ('writer', 'typed_writer') and result.stdout == RESULTS[kind]:
            outcome = 'stdout-match'
    rows[tag] = outcome


def compiler(args, name, cache):
    tool = args.tools / name / 'ryupy'
    check(tool.is_file() and not tool.is_symlink(), tool)
    env = dict(os.environ, XDG_CACHE_HOME=str(cache))
    check(not any(k.startswith('RYUPY_') for k in env), '拒绝隐藏 runtime 等环境覆盖')
    return [tool, '--native'], env


def verify_runtime(args, name, cache):
    # 清单中历史 sha256 字段可为空；独立核对全新缓存字节与本次真正内嵌的 runtime。
    dll, = (cache / 'ryupy/runtime').glob('*/RyuPy.Runtime.dll')
    cli = args.tools / name / 'ryupy'
    with cli.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as image:
        check(image[:4] == b'\x7fELF' and image.find(dll.read_bytes()) != -1, '缺少内嵌 runtime')
    result = {'cli': digest(cli), 'runtime': digest(dll), 'size': dll.stat().st_size}
    check(result['runtime'] == (args.tools / (name + '.sha256')).read_text().strip(), name)
    return result


def packed(rows, args, root, app, argv, env, pins, trial):
    dest = root / 'publish'
    evidence = args.evidence
    built = invoke([*argv, 'build', app / 'entry.py', '--onefile', '-o', dest], root, evidence, 'build', env=env)
    check(built.returncode == 0 and files(app) == pins, '构建失败或输入变化')
    manifest, = (dest / 'entry.dist').rglob('ryupy-artifact.json')
    data = json.loads(manifest.read_bytes())
    modules = data['modules']
    check(data['kind'] == 'ryupy-native-aot-artifact' and data['target']['rid'] == 'linux-x64'
          and data['target']['native_format'] == 'ELF' and data['compiler']['options']['instance_modules'] == []
          and {m['name'] for m in modules} == {'__main__', *KINDS} and len(modules) == 1 + len(KINDS)
          and all(m['environment_reason'] == 'policy-disabled' for m in modules), modules)
    entry, managed = data['build_inputs']
    check(entry['role'] == 'compiled_managed_input' and managed['relative_path'] == 'RyuPy.Runtime.dll'
          and managed['role'] == 'runtime_managed_input' and managed['size'] == trial['size'], managed)
    check(verify_runtime(args, 'trial', Path(env['XDG_CACHE_HOME'])) == trial, '缓存变更')
    shutil.copyfile(manifest, evidence / 'artifact.json')
    product, = (dest / 'entry.onefile').iterdir()
    check(product.name == 'entry' and os.access(product, os.X_OK) and product.read_bytes()[:4] == b'\x7fELF', 'ELF')
    before = digest(product)
    (evidence / 'onefile.sha256').write_text(before + '\n')
    moved = root / '显示 槽'
    moved.mkdir()
    exe = product.rename(moved / 'entry')
    exe.chmod(0o555)
    paths = (app, dest, root / 'stock-cache', root / 'trial-cache')
    for path in paths:
        shutil.rmtree(path)
    check(not any(p.exists() for p in paths) and list(moved.iterdir()) == [exe], '搬迁')
    for turn in (1, 2):
        for key in KINDS:
            tag = f'moved-{turn}-{key}'
            cwd = root / tag
            cwd.mkdir()
            minimal = dict(PATH='', LANG='C.UTF-8', HOME=str(cwd), TMPDIR=str(cwd),
                           PYTHONHOME='/missing', PYTHONPATH='/missing', DOTNET_ROOT='/missing')
            result = invoke([exe, key], cwd, evidence, tag, env=minimal)
            observe(rows, tag, result, key, False)
            check(digest(exe) == before, '产物变化')


def exercise(args, root):
    app = sources(root, args)
    pins = files(app)
    (args.evidence / 'source.json').write_text(json.dumps(pins, sort_keys=True))
    rows = {}
    for python, version in ((args.older, '3.9.25'), (args.python, '3.12.13')):
        for key in KINDS:
            for mode, cmd in [('jit', [app / ('run_' + key + '.py')]), ('bundle', [app / 'entry.py', key])]:
                proc = invoke([python, '-BES', *cmd], root, args.evidence, f'{version}-{mode}-{key}',
                              env={'LC_ALL': 'C.UTF-8'})
                same(proc, RESULTS[key])
    check(files(app) == pins, 'CP 输入变化')
    if not args.tools:
        return
    stamps = {}
    for name in ('stock', 'trial'):
        cache = root / (name + '-cache')
        cache.mkdir()
        argv, env = compiler(args, name, cache)
        for key in KINDS:
            tag = f'{name}-jit-{key}'
            proc = invoke([*argv, 'run', app / ('run_' + key + '.py')], root, args.evidence, tag, env=env)
            observe(rows, tag, proc, key, name == 'stock')
        check(files(app) == pins, 'CLI 输入变化')
        stamps[name] = verify_runtime(args, name, cache)
    (args.evidence / 'cli.json').write_text(json.dumps(stamps, sort_keys=True))
    check(all(stamps['stock'][k] != stamps['trial'][k] for k in ('runtime', 'cli')), '对照制品未变化')
    try:
        packed(rows, args, root, app, argv, env, pins, stamps['trial'])
    finally:
        print('显示对照。拒绝和已知差异均非匹配：', rows)
        (args.evidence / 'results.json').write_text(json.dumps(rows, sort_keys=True))
    check(len(rows) == 4 * len(KINDS) and 'unexpected' not in rows.values(), '新的差异，查看原输出')


def main():
    p = argparse.ArgumentParser()
    for key in ('python', 'older', 'archive', 'tools', 'evidence'):
        p.add_argument('--' + key, type=Path, required=key not in ('archive', 'tools'))
    args = p.parse_args()
    check(__debug__ and all(v.is_absolute() for v in vars(args).values() if v), '禁 -O，使用绝对路径')
    args.evidence.mkdir()
    with tempfile.TemporaryDirectory() as directory:
        exercise(args, Path(directory))


if __name__ == '__main__':
    main()

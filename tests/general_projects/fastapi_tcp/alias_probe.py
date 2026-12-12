"""Linux FastAPI 私有副本三臂诊断；不改发布清单，也不据此认定任意 dlopen 均可省略别名。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ALIAS = 'libpython3.13.so'
VERSIONED = ALIAS + '.1.0'
SHIM = 'libryupy_cpython.so'


def audit(exe):
    """逐文件识别 ELF，包括无后缀原生入口、shim、解释器、标准库及 wheel。"""
    root = exe.parent
    data = root / 'internal'
    cfg = json.loads((data / 'ryupy-cpython.json').read_text(encoding='utf-8'))
    assert cfg['library'] == 'python/lib/' + VERSIONED and cfg['shim'] == SHIM, cfg['library']
    edges = {}
    for path in sorted(root.rglob('*')):
        assert not path.is_symlink(), path
        if path.is_dir():
            continue
        assert path.is_file(), path
        with path.open('rb') as stream:
            if stream.read(4) != b'\x7fELF':
                continue
        result = subprocess.run(['readelf', '-W', '-d', path], check=True, timeout=30,
                                capture_output=True, text=True, env=dict(os.environ, LC_ALL='C'))
        assert not result.stderr, (path, result.stderr)
        names = []
        for line in result.stdout.splitlines():
            if '(NEEDED)' in line:
                name = line.split('[', 1)[1].split(']', 1)[0]
                assert name and '/' not in name and name != ALIAS, (path, name)
                names.append(name)
        edges[path.relative_to(root).as_posix()] = names
    assert {exe.name, 'internal/' + SHIM, 'internal/python/lib/' + VERSIONED,
            'internal/python/lib/' + ALIAS, 'internal/python/lib/libpython3.so'} <= edges.keys()
    assert any('/site-packages/' in p for p in edges)
    print('ELF 总数', len(edges), 'libpython DT_NEEDED',
          {p: ds for p, ds in edges.items() if any(d.startswith('libpython') for d in ds)},
          '入口', edges[exe.name], 'shim', edges['internal/' + SHIM], flush=True)


def check_loaded(pid, data):
    """在响应健康检查之后核对真实映射；配置里的路径本身不能证明已加载。"""
    paths = {Path(parts[5]) for line in Path(f'/proc/{pid}/maps').read_text().splitlines()
             if len(parts := line.split(None, 5)) == 6 and parts[5].startswith('/')}
    python = {p for p in paths if p.name.startswith('libpython3.13.so')}
    shim = {p for p in paths if p.name == SHIM}
    assert python == {data / 'python/lib' / VERSIONED} and shim == {data / SHIM}, (python, shim)


def missing_version(exe, work, env):
    """负例必须因指定文件缺失拒绝启动，崩溃、超时或一般性启动错误均不算通过。"""
    db = work / 'negative.db'
    child = dict(env, DATABASE_URL='sqlite+aiosqlite:///' + db.as_posix(),
                 TMP=str(work), TEMP=str(work), TMPDIR=str(work))
    result = subprocess.run([exe], cwd=work, env=child, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=30)
    required = ('无法加载固定libpython：' + str(exe.parent / 'internal/python/lib' / VERSIONED)).encode()
    assert result.returncode > 0 and required in result.stderr, (result.returncode, result.stderr)
    assert not any((work / f).exists() for f in ('port', 'lifecycle', db.name))


def run_probe(exe, work, env, expected, exercise):
    """原目录已通过 strip 调试、清单和完整 HTTP 合同。逐臂新建、复核后才移走单个文件。"""
    audit(exe)
    for label, removed in [('intact', None), ('no-alias', ALIAS), ('no-version', VERSIONED)]:
        with tempfile.TemporaryDirectory(prefix=label, dir=work) as tmp:
            arm = Path(tmp)
            private = shutil.copytree(exe.parent, arm / '独立 副本', symlinks=True) / exe.name
            data = private.parent / 'internal'
            lib = data / 'python/lib'
            for name in (ALIAS, VERSIONED):
                copy = lib / name
                assert copy.is_file() and not copy.is_symlink() and copy.stat().st_nlink == 1
                assert not copy.samefile(exe.parent / 'internal/python/lib' / name)
            if removed:
                (lib / removed).rename(arm / 'withheld')
            if removed == VERSIONED:
                missing_version(private, arm, env)
            else:
                def observe(pid):
                    check_loaded(pid, data)
                actual = exercise([private], 'standalone', arm, env, observe=observe)
                assert actual == expected, label
                for cycle in ('first', 'restart'):
                    host = json.loads((arm / '持久 数据 standalone' / cycle / 'host.json').read_text(encoding='utf-8'))
                    assert Path(host['python_library']) == lib / VERSIONED
                    assert Path(host['shim_library']) == data / SHIM
            print('FastAPI libpython 别名诊断通过', label, flush=True)

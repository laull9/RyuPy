"""真实冻结 A 与候选 B。CP 直接调上游；原生仅验证原始条件片段的异常位置。"""
import tarfile
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd()
OUT = Path(os.environ['RUNNER_TEMP']) / 'logs'
sys.path.insert(0, str(ROOT / 'tests'))
from benchlib.artifact import verified_native


def invoke(label, argv, cwd, timeout=60, env=None):
    print(label, *argv, flush=True)
    run = subprocess.run(argv, cwd=cwd, env=env, timeout=timeout, capture_output=True)
    for suffix, data in [('stdout', run.stdout), ('stderr', run.stderr)]:
        (OUT / (label + '.' + suffix)).write_bytes(data)
    (OUT / (label + '.exit')).write_text(str(run.returncode))
    if run.returncode or (run.stderr and not label.endswith('-build')):
        raise RuntimeError((label, run.returncode, run.stdout[-500:], run.stderr[-1500:]))
    return run


def match(label, expected, observed):
    if not expected or observed != expected:
        raise AssertionError((label, expected[:900], observed[:900]))
    print(label, len(observed), sha256(observed).hexdigest())


def relocate(name, cli, source_data, expected):
    with tempfile.TemporaryDirectory(dir=OUT.parent) as temporary:
        root = Path(temporary)
        build = root / 'inputs'
        build.mkdir()
        source = build / 'sample.py'
        source.write_bytes(source_data)
        out = build / 'out'
        result = invoke(name + '-build', [cli, '--native', 'build', source, '--onefile', '-o', out],
                        build, timeout=900)
        binary = verified_native(out, SimpleNamespace(name='sample'), result.stderr, mode='onefile')
        dist = out / 'sample.dist'
        if (binary != out / 'sample.onefile/sample' or set(binary.parent.iterdir()) != {binary}
                or not dist.is_dir() or dist.is_symlink()):
            raise RuntimeError('单文件或私有发布布局异常')
        for path in dist.rglob('*'):
            if (path.is_symlink() or path.suffix in {'.py', '.pyc'} or path.name == 'cpython-provider.json'
                    or path.name.startswith('libpython')):
                raise RuntimeError(('非纯原生发布', path))
        target = root / '迁移 product'
        target.mkdir()
        moved = Path(shutil.copy2(binary, target / 'sample'))
        digest = sha256(binary.read_bytes()).hexdigest()
        if digest != sha256(moved.read_bytes()).hexdigest():
            raise RuntimeError('搬迁前后字节不一致')
        (OUT / (name + '-elf.sha256')).write_text(digest)
        shutil.rmtree(build)
        if build.exists() or set(target.iterdir()) != {moved}:
            raise RuntimeError('工作目录残留')
        cwd, home, tmp = [root / directory for directory in ('外部 cwd', 'home', 'tmp')]
        for folder in (cwd, home, tmp):
            folder.mkdir()
        env = dict(PATH='', PYTHONHOME='/missing', PYTHONPATH='/missing', DOTNET_ROOT='/missing',
                   HOME=str(home), TMPDIR=str(tmp), LC_ALL='C.UTF-8', XDG_CACHE_HOME=str(home / '.cache'))
        run = invoke(name + '-onefile', [moved], cwd, env=env)
        match(name + '-onefile', expected, run.stdout)


def sentinel(archive):
    assert sha256(archive.read_bytes()).hexdigest() == 'ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de'
    with tarfile.open(archive) as tar:
        data = tar.extractfile('click-8.1.7/src/click/_compat.py').read()
    assert sha256(data).hexdigest() == 'e77d7c6a04296ede24ae82ac6ea0ce6294d25b32ff6026555108934f4e325e67'
    block = b''.join(data.splitlines(keepends=True)[204:277])
    assert sha256(block).hexdigest() == 'b84d14f8dff946003d44224b4bdd884ebff8cf2aaa3ab152521bd52dc6d0f374'
    before, after = (HERE / 'sentinel.py').read_bytes().split(b'# UPSTREAM\n')
    source = before + b'\n' * (204 - before.count(b'\n')) + block + after
    assert source.splitlines()[204:277] == data.splitlines()[204:277]
    return source


def main():
    cp39, path, mode = sys.argv[1:]
    assert mode in ('oracle', 'compare') and __debug__
    sys.path.insert(0, str(HERE))
    from oracle import shift
    archive = Path(path).resolve(strict=True)
    for tag, py in [('39', cp39), ('312', sys.executable)]:
        invoke('upstream-' + tag, [py, '-IBS', HERE / 'oracle.py', archive], ROOT)
    original = (HERE / 'conditions.py').read_bytes()
    sources = dict(sentinel=sentinel(archive), cases=original, shifted=shift(original),
                   truth=(HERE / 'truthiness.py').read_bytes())
    expected = {}
    for name, data in sources.items():
        (OUT / (name + '-source.sha256')).write_text(sha256(data).hexdigest())
        with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
            source = Path(tmp) / 'sample.py'
            source.write_bytes(data)
            first = invoke(name + '-39', [cp39, '-IBS', source], tmp).stdout
            other = invoke(name + '-312', [sys.executable, '-IBS', source], tmp).stdout
            expected[name] = first
            # __bool__ 不是本次修复目标，3.12 指向操作数，A/B 维持 3.9 语句行。
            if name == 'truth':
                assert first.count(b'choose 19\n') == 1
                first = first.replace(b'choose 19\n', b'choose 20\n')
            match(name + '-dual', first, other)
    exact = (b'True [True]\n_force_correct_text_stream 250\n'
             b'_stream_is_misconfigured 211\nis_ascii_encoding 16 True\n')
    match('source', exact, expected['sentinel'])
    if mode == 'oracle':
        return
    failures = []
    for arm in ('A', 'B'):
        cli = ROOT.parent / ('lines-' + arm) / 'target/release/ryupy'
        for name, data in sources.items():
            if arm == 'A' and name not in ('truth', 'sentinel'):
                continue
            want = expected[name]
            if arm == 'A' and name == 'sentinel':
                want = exact.replace(b' 250\n', b' 249\n')
            for phase in ('jit', 'aot'):
                label = '-'.join((arm, name, phase))
                try:
                    if phase == 'aot':
                        relocate(label, cli, data, want)
                    else:
                        with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
                            source = Path(tmp) / 'sample.py'
                            source.write_bytes(data)
                            run = invoke(label, [cli, '--native', 'run', source], tmp, 180)
                            match(label, want, run.stdout)
                except Exception:
                    failures.append(label)
                    traceback.print_exc()
    if failures:
        raise SystemExit(str(failures))


if __name__ == '__main__':
    main()

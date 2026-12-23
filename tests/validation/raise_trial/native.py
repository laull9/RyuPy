"""显式异常真实 JIT 和 Linux 单文件搬迁；同轮双 CP 对照，拒绝输出空匹配。"""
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
PHASE = ROOT / 'tests/e2e/phase3'
OUT = Path(os.environ['RUNNER_TEMP']) / 'logs'
SOURCES = {
    'classes': HERE / 'classes.py',
    'order': HERE / 'order.py',
    'errors': HERE / 'errors.py',
    'spans': HERE / 'spans.py',
    'shift': HERE / 'spans.py',
    'suppress': PHASE / 'm3_6_exception_suppression.py',
    'traceback': PHASE / 'types_traceback_type.py',
}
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


def payload(name):
    return (b'\n' * 11 if name == 'shift' else b'') + SOURCES[name].read_bytes()


def oracle(name, entry, work, cp39):
    first = invoke(name + '-39', [cp39, '-IBS', entry], work).stdout
    other = invoke(name + '-312', [sys.executable, '-IBS', entry], work).stdout
    match(name + '-dual', first, other)
    return first


def relocate(name, cli, expected):
    with tempfile.TemporaryDirectory(dir=OUT.parent) as temporary:
        root = Path(temporary)
        build = root / 'inputs'
        build.mkdir()
        source = build / 'sample.py'
        source.write_bytes(payload(name))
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
        print(name + '-elf', digest)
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


def main():
    cp39, mode = sys.argv[1:]
    assert sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == 'cpython'
    assert mode in ('oracle', 'compare')
    invoke('cp39-version', [cp39, '-IBS', '-c',
           'import sys; assert sys.version_info[:3] == (3,9,25) and sys.implementation.name=="cpython"'], ROOT)
    expected = {}
    with tempfile.TemporaryDirectory(dir=OUT.parent) as temporary:
        work = Path(temporary)
        for name in SOURCES:
            entry = work / (name + '.py')
            entry.write_bytes(payload(name))
            expected[name] = oracle(name, entry, work, cp39)
    # 变形测试：没有换函数或控制流，三个真实传播点必须各自平移。
    before = expected['spans'].split()
    after = expected['shift'].split()
    for index in (0, 2, 4):
        before[index] = str(int(before[index]) + 11).encode()
    match('shift', b' '.join(before), b' '.join(after))
    if mode == 'oracle':
        return
    cli = ROOT / 'target/release/ryupy'
    old = ROOT.parent / 'raise-A/target/release/ryupy'
    failures = []
    for name in SOURCES:
        for kind in ('old', 'jit', 'aot'):
            if kind == 'old' and name not in ('classes', 'spans', 'suppress'):
                continue
            try:
                if kind == 'aot':
                    relocate(name, cli, expected[name])
                    continue
                # JIT 与 NativeAOT 使用独立源目录，不继承其他轮次的中间件。
                with tempfile.TemporaryDirectory(dir=OUT.parent) as temporary:
                    work = Path(temporary)
                    entry = work / 'sample.py'
                    entry.write_bytes(payload(name))
                    label = name + '-' + kind
                    run = invoke(label, [old if kind == 'old' else cli, '--native', 'run', entry], work, 180)
                    if kind == 'old' and name == 'classes':
                        match(label, b'exception causes must derive from BaseException\n', run.stdout)
                    else:
                        match(label, expected[name], run.stdout)
            except Exception:
                failures.append((name, kind))
                traceback.print_exc()
    if failures:
        raise SystemExit(str(failures))


if __name__ == '__main__':
    main()

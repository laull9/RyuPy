"""Linux 单文件独立套件：实际 CLI、独占工作区、错误阻断及进程中断。"""
from pathlib import Path
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

# 测试专用 DOTNET 代理先把发布交给原 SDK；只动这一轮测试私有文件。
PROXY = """#!/usr/bin/env python3
from pathlib import Path
import os, subprocess, sys, time, shutil
args = sys.argv[1:]
mode = os.environ['FAULT']
assert Path.cwd().is_relative_to(Path(os.environ['SCRATCH'])) or args[0] != 'publish'
if args[:2] == ['publish', 'Launcher.csproj'] and mode == 'interrupt':
    Path(os.environ['MARK']).touch(exist_ok=False)
    time.sleep(180)
    sys.exit(91)
if args[:2] == ['publish', 'Launcher.csproj'] and mode == 'duel':
    Path(os.environ['MARK']).touch(exist_ok=False)
    deadline = time.monotonic() + 1200
    while not (Path(os.environ['SCRATCH']) / 'resume').exists():
        if time.monotonic() >= deadline:
            sys.exit(92)
        time.sleep(.1)
if args[:2] == ['publish', 'Launcher.csproj'] and mode == 'race':
    # 独立进程抢占原本空闲的交付名；空目录也不能被改写。
    target = Path(os.environ['SCRATCH']) / 'out/app.detached'
    assert not target.exists()
    target.mkdir()
    Path(os.environ['MARK']).write_text(str(target.stat().st_ino))
if args[0] != 'publish' or Path(args[1]).name != 'Host.csproj' or mode in ('interrupt', 'race', 'duel'):
    os.execv(os.environ['SDK'], [os.environ['SDK'], *args])
subprocess.run([os.environ['SDK'], *args], check=True)
folder = Path(args[args.index('-o')+1])
assert folder.is_relative_to(Path(os.environ['SCRATCH']))
debug, = folder.glob('RyuPyAotHost_*.dbg')
if mode == 'crc':
    with debug.open('r+b') as f:
        f.seek(-1, 2)
        value = f.read(1)[0]
        f.seek(-1, 2)
        f.write(bytes([value ^ 1]))
elif mode == 'link':
    subprocess.run(['objcopy','--remove-section=.gnu_debuglink',debug.with_suffix('')], check=True)
elif mode == 'elf':
    # 保留全部节、debuglink、Build ID 和原始 .dbg，只有发布 ELF 末尾变化。
    with debug.with_suffix('').open('ab') as f:
        f.write(b'!')
elif mode == 'program':
    (Path(args[1]).parent / 'Program.cs').write_text('foreign source')
elif mode == 'other':
    shutil.copyfile(os.environ['OTHER'], debug)
elif mode == 'missing':
    debug.unlink()
else:
    raise AssertionError(mode)
Path(os.environ['MARK']).touch(exist_ok=False)
"""

STEM = '中文 应用'
SOURCE = '''import sys
def fail():
    raise ValueError("debug witness")
if len(sys.argv) > 1:
    fail()
print(987654)
'''


def fail_build(cli, mode, other):
    with tempfile.TemporaryDirectory(prefix='kit-reject-') as temp:
        root = Path(temp).resolve()
        proxy, mark = root / 'dotnet-proxy', root / 'ready'
        proxy.write_text(PROXY)
        proxy.chmod(0o700)
        src = root / 'app.py'
        src.write_text(SOURCE)
        out = root / 'out'
        command = [cli, src, '--native', '--mode', 'onefile', '--onefile-symbols', 'detached', '-o', out]
        env = dict(os.environ, TMPDIR=str(root), DOTNET=str(proxy), SDK=shutil.which('dotnet'),
                   MARK=str(mark), SCRATCH=str(root), FAULT=mode, OTHER=str(other))
        with subprocess.Popen(command, cwd=root, env=env, start_new_session=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            try:
                deadline = time.monotonic() + 900
                while not mark.exists() and time.monotonic() < deadline and p.poll() is None:
                    time.sleep(.1)
                if mode == 'interrupt' and mark.exists():
                    kit, = out.glob('.ryupy-symbols-*.build/release/symbols/embedded.json')
                    assert not os.path.lexists(kit.parent / 'pair.json')
                    assert (kit.parent / 'original.json').is_file() and len(list((kit.parent / 'image').iterdir())) == 2
                    assert kit.is_file() and not (out / 'app.detached').exists()
                    os.killpg(p.pid, signal.SIGTERM)
                if mode == 'duel' and mark.exists():
                    # 两个真正的 CLI 均在空目标开始。后者先提交，前者不得接管。
                    target = out / 'app.detached'
                    assert not target.exists()
                    winner = root / '另一份' / 'app.py'
                    winner.parent.mkdir()
                    winner.write_text('print(123456)')
                    second = [cli, winner, *command[2:]]
                    subprocess.run(second, cwd=root, check=True, env=dict(os.environ, TMPDIR=str(root)),
                                   timeout=1100)
                    inode = target.stat().st_ino
                    def snapshot():
                        return {f.relative_to(target): f.read_bytes() for f in target.rglob('*') if f.is_file()}
                    committed = snapshot()
                    assert len(committed) == 7
                    (root / 'resume').touch(exist_ok=False)
                _, err = p.communicate(timeout=600 if mode in ('duel', 'race') else 120)
            finally:
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait(timeout=10)
        assert mark.is_file() and p.returncode, err[-2000:]
        target = out / 'app.detached'
        if mode == 'duel':
            assert target.stat().st_ino == inode and snapshot() == committed
            assert subprocess.check_output([target / 'onefile/app'], cwd=root, timeout=30) == b'123456\n'
            assert len(list(out.glob('.ryupy-symbols-*.build/app.dist'))) == 2
        elif mode == 'race':
            assert target.stat().st_ino == int(mark.read_text()) and not any(target.iterdir())
        else:
            assert not os.path.lexists(target)
        if mode == 'interrupt':
            assert p.returncode == -signal.SIGTERM, p.returncode
        else:
            expected = {'crc': 'GNU debuglink 名称或 CRC', 'link': '入口缺少 GNU debuglink',
                        'program': '调试宿主入口源码不匹配', 'other': '符号 Build ID 不匹配',
                        'race': '独立符号套件提交失败', 'duel': '独立符号套件提交失败',
                        'elf': 'SDK / 发布 / 交付目录不是同一调试对', 'missing': '清单缺少 SDK 符号'}[mode]
            assert expected in err.decode(), err[-2000:]
        print('未发布半套', mode, flush=True)


def success(cli, other):
    with tempfile.TemporaryDirectory(prefix='kit-check-') as temp:
        root = Path(temp).resolve()
        src, out = root / (STEM + '.py'), root / '输出 根'
        src.write_text(SOURCE)
        target = out / (STEM + '.detached')
        target.mkdir(parents=True)
        user = target / 'user'
        user.write_bytes(b'keep')
        command = [cli, src, '--native', '--onefile', '--onefile-symbols', 'detached',
                   '--onefile-compression', 'balanced', '-o', out]
        result = subprocess.run(command, cwd=root, capture_output=True, timeout=60)
        assert result.returncode and user.read_bytes() == b'keep' and list(out.iterdir()) == [target]
        target.rename(root / '用户目录')
        subprocess.run(command, cwd=root, check=True, timeout=1200)
        assert target.stat().st_mode & 0o777 == 0o700
        exe = target / 'onefile' / STEM
        assert list(exe.parent.iterdir()) == [exe]
        kit = target / 'symbols'
        proof = json.loads((kit / 'pair.json').read_bytes())
        assert proof['entry'] == STEM and proof['detached']['relative_path'] == proof['elf']['debuglink']
        for path in [kit, *kit.rglob('*')]:
            assert path.stat().st_mode & 0o777 == (0o700 if path.is_dir() else 0o600)
        shutil.copyfile(kit / 'image' / proof['elf']['debuglink'], other)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from archive import tamper
        tamper(target, proof)
        before = exe.read_bytes()
        repeat = subprocess.run(command, cwd=root, capture_output=True, timeout=60)
        assert repeat.returncode and exe.read_bytes() == before
        public, private = root / '单独 分发', root / '调试 留存'
        public.mkdir()
        shutil.copy2(exe, public)
        shutil.move(kit, private)
        shutil.rmtree(out)
        src.unlink()
        info = proof['elf']
        for name in (STEM, info['debuglink']):
            lines = subprocess.check_output(['addr2line', '-f', '-e', private / 'image' / name,
                                             info['address']], text=True).splitlines()
            assert lines[0] == info['symbol'] and '/Program.cs:1' in lines[1], lines[:1]
        unpack = root / '临时'
        unpack.mkdir()
        env = dict(PATH='', HOME=str(public), TMPDIR=str(unpack), LC_ALL='C.UTF-8')
        for args in ([], ['raise']):
            r = subprocess.run([public / STEM, *args], cwd=public, env=env, capture_output=True, timeout=30)
            if args:
                assert r.returncode == 1 and not r.stdout and b'ValueError: debug witness' in r.stderr
                assert b'line 3, in fail' in r.stderr
            else:
                assert (r.returncode, r.stdout, r.stderr) == (0, b'987654\n', b'')
            assert not any(unpack.iterdir())
        print('不可覆盖、单独搬迁、成功与 traceback、显式符号恢复通过', flush=True)


if __name__ == '__main__':
    assert __debug__ and sys.platform == 'linux'
    binary = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='kit-other-') as dest:
        other = Path(dest) / 'other.dbg'
        for test in (sys.argv[2:] or ['success', 'other', 'race', 'program', 'elf', 'duel', 'interrupt', 'crc', 'link', 'missing']):
            if test == 'success':
                success(binary, other)
            else:
                if test == 'other':
                    assert other.is_file(), 'run success before other'
                fail_build(binary, test, other)

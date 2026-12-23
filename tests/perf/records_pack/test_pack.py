"""本地 GNU 真 ELF 夹具与实际 CP 原件；不代替 Release CLI。"""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from timing import ARMS, SOURCE, schedule, sample
from products import verify, MANIFEST, digest, debuglink


def elf_fixture(root):
    out = root / 'out'
    tree = out / '.ryupy-symbols-test.build'
    host = tree / 'records.build/attempt-1/ryupy-aot-0/host'
    dist = tree / 'records.dist'
    release = out / 'records.detached'
    kit = release / 'symbols'
    image = kit / 'image'
    native = host / 'bin/Release/net10.0/linux-x64/native'
    publish = host.parent / 'publish'
    for p in (native, publish, dist, image, release / 'onefile'):
        p.mkdir(parents=True)
    name = 'RyuPyAotHost_1_2_3'
    side = name + '.dbg'
    symbol = name + '_Program__Main'
    (host / 'sdk.version').write_text('10.0.403')
    (host / 'Host.csproj').write_text('<Project><PropertyGroup><PublishAot>true</PublishAot>'
                                      f'<AssemblyName>{name}</AssemblyName></PropertyGroup></Project>')
    (host / 'Program.cs').write_text(f'int {symbol}(void){{return 0;}}\nint main(void){{return {symbol}();}}\n')
    subprocess.run(['cc', '-g', '-Wl,--build-id', '-x', 'c', str(host / 'Program.cs'), '-o', name],
                   cwd=native, check=True)
    for args in (['--only-keep-debug', name, side], ['--strip-debug', name],
                 ['--add-gnu-debuglink=' + side, name]):
        subprocess.run(['objcopy', *args], cwd=native, check=True)
    address, = [x.split()[0] for x in subprocess.check_output(['nm', native / side], text=True).splitlines()
                if x.endswith(' ' + symbol)]
    for f in (name, side):
        shutil.copy2(native / f, publish / f)
        for folder in (dist,image):
            shutil.copy2(native / f, folder / ('records' if f == name else side))
    shutil.copy2(host / 'Program.cs', kit)
    shutil.copy2(native / name, release / 'onefile/records')
    debug = dict(relative_path=side, size=(dist / side).stat().st_size, role='unclassified_sidecar')
    exe = dict(relative_path='records', size=(dist / 'records').stat().st_size, role='native_executable')
    (dist / 'user.dbg').write_bytes(b'keep')
    user = dict(relative_path='user.dbg', size=4, role='unclassified_sidecar')
    for path, rows in ((kit / 'original.json', [debug,exe,user]), (kit / 'embedded.json',[exe,user])):
        path.write_text(json.dumps(dict(toolchain=dict(sdk_version='10.0.403'), artifacts=rows)))
    shutil.copy2(kit / 'original.json', dist / MANIFEST)
    build_id, crc = debuglink(dist / 'records', side)
    paths = dict(onefile=release / 'onefile/records', image=image / 'records', debug=image / side,
                 original=kit / 'original.json', embedded=kit / 'embedded.json')
    ticket = dict(schema=2, entry='records', sdk='10.0.403', detached=debug,
                  elf=dict(debuglink=side, crc32=f'{crc:08x}', build_id=build_id, symbol=symbol, address=address),
                  sha256={k:digest(v) for k,v in paths.items()})
    (kit / 'pair.json').write_text(json.dumps(ticket))
    for p in [release, kit, *kit.rglob('*')]:
        p.chmod(0o700 if p.is_dir() else 0o600)
    return out,release,publish / side


class TestFactorial(unittest.TestCase):
    def test_release(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            out,release,debug = elf_fixture(root)
            verify(out, release, root / 'slim')
            self.assertEqual((root / 'slim/user.dbg').read_bytes(), b'keep')
            data = debug.read_bytes()
            debug.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            with self.assertRaises(AssertionError):
                verify(out, release, root / 'bad')

    def test_schedule(self):
        rows = list(schedule())
        self.assertEqual(len(rows),28)
        for i in range(7):
            self.assertEqual(Counter(r[i] for r in rows),Counter(ARMS*4))
        self.assertEqual(Counter(r[i:i+2] for r in rows for i in range(6)),
                         Counter({a+b:4 for a in ARMS for b in ARMS if a != b}))
        for a in ARMS:
            for b in ARMS:
                if a != b:
                    self.assertEqual(sum(r.index(a) < r.index(b) for r in rows),14)

    def test_cp(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            cwd = root / 'cwd'
            cwd.mkdir()
            tmp = root / 'tmp'
            tmp.mkdir()
            env = dict(TMPDIR=str(tmp), PATH='/nonexistent', HOME=t, LC_ALL='C.UTF-8')
            r = sample([sys.executable, '-B', SOURCE],cwd,env)
            self.assertGreater(r['exit_ns'], r['first_byte_ns'])
            with self.assertRaises(AssertionError):
                sample([sys.executable, '-c', 'print(1)'],cwd,env)


if __name__ == '__main__':
    unittest.main()

"""无入口探针的正式试验 CLI。ELF 输入凭据、目录检查及单文件双搬迁，不证明内存无源。"""
import json
import os
from pathlib import Path
import runpy
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(ROOT / 'namedtuple_prefix/check.py'))
check, digest, same, invoke = (BASE[k] for k in ('check', 'digest', 'same', 'invoke'))


def packed(args, entry, expected, env, runtime_sha):
    root, evidence = entry.parent.parent, args.evidence
    dest = root / 'publish'
    sources = {p: p.read_bytes() for p in entry.parent.rglob('*.py')}
    check(len(sources) == 2 and digest(entry.parent / 'pyparsing/__init__.py') == BASE['PREFIXES'][128],
          '原始 128 行前缀')
    built = invoke([args.tools / 'trial/ryupy', '--native', 'build', entry, '--onefile', '-o', dest],
                   root, evidence, 'onefile-build', env=env)
    check(not built.returncode and sources == {p: p.read_bytes() for p in entry.parent.rglob('*.py')},
          '构建错误或源码变化')
    attempt, = (dest / 'entry.build').glob('attempt-*')
    pe, runtime = attempt / 'entry.dll', attempt / 'RyuPy.Runtime.dll'
    check(digest(runtime) == runtime_sha, '无探针 CLI 内嵌 runtime 不符')
    rsp, = attempt.glob('ryupy-aot-*/host/obj/Release/net10.0/linux-x64/native/*.ilc.rsp')
    refs = [Path(line[3:]) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.startswith('-r:')]
    for p in (pe, runtime):
        check([f for f in refs if f.name == p.name] == [p] and p.is_file() and not p.is_symlink(), p)
    check(not any(f.name == 'RyuPy.CPython.dll' for f in refs), '不得链接 CP provider')
    launcher, = attempt.glob('ryupy-aot-*/host/Program.cs')
    check('global::RyuPy.Generated.Module.Main(args)' in launcher.read_text(), '非静态入口')
    dist = dest / 'entry.dist'
    manifest, = dist.rglob('ryupy-artifact.json')
    data = json.loads(manifest.read_bytes())
    check(data['kind'] == 'ryupy-native-aot-artifact' and data['target']['rid'] == 'linux-x64'
          and data['toolchain']['sdk_version'] == '10.0.404'
          and data['compiler']['options']['instance_modules'] == []
          and sorted(m['name'] for m in data['modules']) == ['__main__', 'pyparsing']
          and all(m['environment_reason'] == 'policy-disabled' for m in data['modules']), data['modules'])
    for role, path in (('compiled_managed_input', pe), ('runtime_managed_input', runtime)):
        row, = [r for r in data['build_inputs'] if r['role'] == role]
        check(row['size'] == path.stat().st_size and row['sha256'] in ('', digest(path)), role)
    for p in dist.rglob('*'):
        check(not p.is_symlink() and p.suffix not in {'.py', '.pyc', '.pyo', '.dll'}
              and not p.name.startswith(('libpython', 'libryupy_cpython')), p)
    exe, = (dest / 'entry.onefile').iterdir()
    check(exe.name == 'entry' and not exe.is_symlink() and os.access(exe, os.X_OK), exe)
    for p in (exe, dist / 'entry'):
        image = p.read_bytes()
        check(image[:4] == b'\x7fELF' and not any(raw in image for raw in sources.values()), p)
    for p in (manifest, rsp):
        shutil.copyfile(p, evidence / p.name)
    hashes = {str(p.relative_to(root)): digest(p) for p in (pe, runtime, launcher, rsp, manifest, dist / 'entry', exe)}
    (evidence / 'inputs.json').write_text(json.dumps(hashes, sort_keys=True))
    print('原生输入与输出', hashes)
    saved = digest(exe)
    moved = root / '独立 前缀'
    moved.mkdir()
    binary = exe.rename(moved / 'entry')
    binary.chmod(0o555)
    shutil.rmtree(dest)
    shutil.rmtree(entry.parent)
    check(not dest.exists() and not entry.parent.exists(), '未删除输入或构建目录')
    for step in ('first', 'second'):
        cwd = root / step
        cwd.mkdir()
        clean = dict(PATH='', LC_ALL='C.UTF-8', HOME=str(cwd), TMPDIR=str(cwd),
                     PYTHONHOME='/invalid', PYTHONPATH='/invalid', DOTNET_ROOT='/invalid')
        same(invoke([binary], cwd, evidence, 'moved-' + step, env=clean), expected)
        check(digest(binary) == saved and not list(cwd.iterdir()), '搬迁后文件变化或临时目录残留')

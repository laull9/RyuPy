"""同一未改发布源的整包，对比逐字节前缀。仅诊断，不把前缀算进项目通过数。"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = runpy.run_path(str(HERE.parent / 'sibling_overlap/check.py'))
check, invoke, same, digest = [PREV[k] for k in ('check', 'invoke', 'same', 'digest')]
PREFIXES = {
    105: 'ef51eaf8158d024c0cc16a8513614def1754c907e7def8963cad07a9eaf24910',
    115: '7371678fc56bc13a47907ef26976577262f0af2ab875a2bb854789134a18a70b',
    118: 'c2cd273f3295e3ea165368d2189a961153f59ce45a7fba766448a3639f627b7b',
    122: '5a48216e3b55c44dad1f0bb501268d462d8f90c1a48a32d560fa3ef505b49485',
    128: '5e476aaa6d82993e6b241f9e9c998061f691461da03dc2a9d8406a27530c21d9',
}
RAW = '946049f0c323d415bf58dbec3b41f308dfaf2fcad4cff1e1db06a77098182877'
ENTRY = """import pyparsing as p
cls = p.version_info
x = cls(3, 1, 2, 'final', 1)
y = cls(3, 1, 2, 'candidate', 4)
print('fields', len(x), x._fields, x.major, x.releaselevel, y.serial)
"""
FIELDS = b"fields 5 ('major', 'minor', 'micro', 'releaselevel', 'serial') 3 final 4\n"
PROPERTY = b'version 3.1.2 3.1.2rc4\n'
FORMAT = b"""pyparsing.version_info(major=3, minor=1, micro=2, releaselevel='candidate', serial=4)
"""
LIVE = b"""3.1.2 pyparsing 3.1.2rc4 / 06 Mar 2024 07:08 UTC
pyparsing 3.1.2 / changed 3.1.2
"""


def specimen(folder, data, limit):
    body = b''.join(data.splitlines(keepends=True)[:limit])
    check(sha256(body).hexdigest() == PREFIXES[limit], limit)
    folder.mkdir()
    package = folder / 'pyparsing'
    package.mkdir()
    (package / '__init__.py').write_bytes(body)
    entry = folder / 'entry.py'
    code, result = ENTRY, FIELDS
    if limit >= 115:
        code += "print('version', x.__version__, y.__version__)\n"
        result += PROPERTY
    if limit in (118, 122):
        code += """try:
    print(str(x))
except NameError:
    print('time absent')
"""
        result += b'time absent\n'
    if limit >= 122:
        code += 'print(repr(y))\n'
        result += FORMAT
    if limit == 128:
        code += """print(p.__version__, str(y))
p.__version_time__ = 'changed'
p.NamedTuple = int
print(str(x), p.version_info(3, 1, 2, 'final', 1).__version__)
"""
        result += LIVE
    entry.write_text(code)
    return entry, result


def packed(args, work, entry, label):
    dest = work / 'output'
    built = invoke([args.ryupy, '--native', 'build', entry, '--onefile', '-o', dest],
                   work, args.evidence, label + '-build')
    check(digest(entry.parent / 'pyparsing/__init__.py') == PREFIXES[128], '构建修改输入')
    if built.returncode:
        check(not (dest / 'entry.onefile').exists(), '失败后有产物')
        return built
    manifest, = (dest / 'entry.dist').rglob('ryupy-artifact.json')
    data = json.loads(manifest.read_bytes())
    check(data['kind'] == 'ryupy-native-aot-artifact' and data['target']['rid'] == 'linux-x64'
          and data['compiler']['options']['instance_modules'] == []
          and len(data['modules']) == 2 and {m['name'] for m in data['modules']} == {'__main__', 'pyparsing'}
          and all(m['environment_reason'] == 'policy-disabled' for m in data['modules']), data['modules'])
    shutil.copyfile(manifest, args.evidence / 'artifact.json')
    product, = (dest / 'entry.onefile').iterdir()
    check(product.name == 'entry' and os.access(product, os.X_OK) and product.read_bytes()[:4] == b'\x7fELF',
          '产物不是 ELF')
    digest_before = digest(product)
    (args.evidence / 'onefile.sha256').write_text(digest_before + '\n')
    moved = work / '独立 前缀'
    moved.mkdir()
    exe = product.rename(moved / 'entry')
    exe.chmod(0o555)
    shutil.rmtree(dest)
    shutil.rmtree(entry.parent)
    check(not entry.parent.exists() and not dest.exists(), '源输入或构建未移除')
    runs = []
    for n in (1, 2):
        cwd = work / ('empty-' + str(n))
        cwd.mkdir()
        env = dict(PATH='', LC_ALL='C.UTF-8', HOME=str(cwd), TMPDIR=str(cwd),
                   PYTHONHOME='/invalid', PYTHONPATH='/invalid', DOTNET_ROOT='/invalid')
        runs.append(invoke([exe], cwd, args.evidence, label + '-moved-' + str(n), env=env))
        check(digest(exe) == digest_before, '产物变化')
    check((runs[0].returncode, runs[0].stdout, runs[0].stderr) ==
          (runs[1].returncode, runs[1].stdout, runs[1].stderr), '两次搬迁结果不同')
    print('ELF SHA-256', digest_before)
    return runs[0]


def measure(args, workspace):
    versions = [(args.python, '3.12.13'), (args.older, '3.9.25')]
    PREV['original'](args, workspace)
    dist = args.archive or workspace / '_dist/pyparsing-3.1.2.tar.gz'
    package = dist.parent.parent / 'pyparsing-3.1.2/pyparsing-3.1.2/pyparsing'
    inputs = {p: digest(p) for p in package.rglob('*.py')}
    data = (package / '__init__.py').read_bytes()
    check(sha256(data).hexdigest() == RAW, '不是完整上游')
    baseline = []
    entry = ROOT / 'tests/projects/entries/pyparsing_sample.py'
    for exe, version in versions:
        proc = invoke([exe, '-IBS', HERE / 'original.py', package], workspace,
                      args.evidence, 'live-' + version)
        check(not proc.returncode and not proc.stderr, proc.stderr)
        baseline.append(proc.stdout)
        same(invoke([exe, '-BS', entry], workspace, args.evidence, 'entry-' + version,
                    env={'LC_ALL': 'C.UTF-8', 'PYTHONPATH': str(package.parent)}),
             b"['alpha', 'beta']\n{'value': '42'}\n")
    check(baseline[0] == baseline[1], 'CP 输出不符')
    stamps = {str(p.relative_to(package)): h for p, h in inputs.items()}
    (args.evidence / 'source-hashes.json').write_text(json.dumps(stamps, sort_keys=True))
    rows = {}
    if args.ryupy:
        original = invoke([args.ryupy, '--native', 'run', entry, '-I', package.parent],
                          workspace, args.evidence, 'whole-jit')
        rows['whole'] = original, b"['alpha', 'beta']\n{'value': '42'}\n"
    for limit in PREFIXES:
        folder = workspace / str(limit)
        folder.mkdir()
        entry, expected = specimen(folder / 'src', data, limit)
        for exe, version in versions:
            same(invoke([exe, '-BES', entry], folder, args.evidence, str(limit) + '-' + version,
                        env={'LC_ALL': 'C.UTF-8'}), expected)
        if args.ryupy:
            proc = invoke([args.ryupy, '--native', 'run', entry], folder, args.evidence, str(limit) + '-jit')
            rows[str(limit)] = proc, expected
            check(digest(entry.parent / 'pyparsing/__init__.py') == PREFIXES[limit], '提取片段变化')
            if limit == 128:
                rows['packed'] = packed(args, folder, entry, str(limit)), expected
    check(inputs == {p: digest(p) for p in package.rglob('*.py')}, '上游源码变化')
    if not args.ryupy:
        return
    summary = {}
    for key, (proc, expected) in rows.items():
        output = proc.stderr.decode(errors='replace').splitlines()
        sites = [output[i + 1] for i, text in enumerate(output[:-1])
                 if text == '[E0100] Error: 暂不支持 `from ... import *`']
        if not proc.returncode and proc.stdout == expected and not proc.stderr:
            verdict = 'matched'
        elif key == 'whole' and proc.returncode == 1 and not proc.stdout and all(
                any(s.endswith('/pyparsing/__init__.py:' + site + ' ]') for s in sites)
                for site in ('134:19', '136:22')):
            verdict = 'blocked-stars'
        elif key not in ('whole', '105') and proc.returncode == 1 and not proc.stdout and output[-1:] == [
                'NotImplementedError: NamedTuple class slot __version__ is not supported']:
            verdict = 'blocked-version-property'
        else:
            verdict = 'unexpected'
        summary[key] = verdict
    print('诊断结果（blocked 并非通过）', summary)
    (args.evidence / 'observations.json').write_text(json.dumps(summary, sort_keys=True))
    check('unexpected' not in summary.values() and summary['105'] == 'matched', '出现新阻断，检查原日志')


def main():
    parser = argparse.ArgumentParser()
    for key in ('python', 'older', 'evidence', 'ryupy', 'archive'):
        parser.add_argument('--' + key, type=Path, required=key not in ('ryupy', 'archive'))
    args = parser.parse_args()
    check(__debug__ and all(p.is_absolute() for p in vars(args).values() if p), '绝对路径，禁 -O')
    args.evidence.mkdir()
    with tempfile.TemporaryDirectory() as root:
        measure(args, Path(root))


if __name__ == '__main__':
    main()

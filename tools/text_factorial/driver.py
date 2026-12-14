"""Stand-alone, hash-pinned staging. All runtime edits stay in an extracted test copy."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

BASE = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
HERE = Path(__file__).resolve().parent
TEMP = Path(os.environ['RUNNER_TEMP'])
WORK = TEMP / 'body-work'
OUT = TEMP / 'results'
ARMS = 'ARSB'
TARGET = {
    'runtime/RyuPy.Runtime/PyRegexUnicode.cs': '6579f3a9e1bd4543c7cf98140e5e9b215d0e3aae',
    'runtime/RyuPy.Runtime/PyText.cs': '3659679810ea665362d2120f4f08ff9bf6b1dfea',
    'runtime/RyuPy.Runtime/RyuPy.Runtime.csproj': 'c63c9959279647f08e582ea5bcda1bb8aae798b1',
}


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def blob(file):
    data = file.read_bytes()
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def once(src, old, new):
    assert src.count(old) == 1, old
    return src.replace(old, new)


def verify_source():
    files = git('ls-tree', '-r', '-z', BASE, '--', 'runtime/RyuPy.Runtime', 'runtime/Directory.Build.props')
    expected = {line.split('\t')[1]: line.split('\t')[0].split()[2] for line in files.split('\0') if line}
    assert expected['runtime/RyuPy.Runtime/PyText.cs'] == 'bc647c4e9097c5229d8f459800793f4802815021'
    assert expected['runtime/RyuPy.Runtime/PyRegexUnicode.cs'] == '3024714547a333e79f9aeaafdc7ead6f03c04898'
    assert expected['runtime/RyuPy.Runtime/RyuPy.Runtime.csproj'] == '8c67df2531d7d64e5b67bc595889e35834059463'
    for arm in ('stock', 'candidate'):
        src = WORK / arm
        tree = {}
        for f in src.rglob('*'):
            assert not f.is_symlink()
            if f.is_file():
                assert f.stat().st_nlink == 1
                tree[f.relative_to(src).as_posix()] = blob(f)
        assert tree == (expected if arm == 'stock' else expected | TARGET)
    return expected


def stage():
    assert git('rev-parse', 'HEAD') == BASE
    tree = git('rev-parse', 'HEAD^{tree}')
    src = WORK / 'stock'
    cand = WORK / 'candidate'
    shutil.copytree(src, cand)
    subprocess.run(['git', 'apply', '--whitespace=error', str(HERE / 'factors.patch')], cwd=cand, check=True)
    verify_source()
    out = TEMP / 'adapt'
    recipe = out / 'recipe_confirm'
    effect = out / 'coordinate_effect'
    recipe.mkdir(parents=True)
    effect.mkdir()
    with (TEMP / 'tests.tar').open('xb') as bundle:
        subprocess.run(['git', 'archive', BASE, 'runtime/RyuPy.Runtime.Tests'], stdout=bundle, check=True)
    for directory in (src, cand):
        tests = directory / 'runtime/RyuPy.Runtime.Tests'
        subprocess.run(['tar', '-xf', TEMP / 'tests.tar', '-C', directory], check=True)
        shutil.copyfile(HERE / 'Proof.cs.txt', tests / 'FactorProofTests.cs')
    builds = Path('tools/recipe_confirm/builds.py')
    confirm = Path('tools/recipe_confirm/confirm.py')
    run = Path('tools/coordinate_effect/run.py')
    assert blob(builds) == '0aaffc2b122849c862c78a66031b5ee1775cf1da'
    assert blob(confirm) == '8b7e7b78eb3806cabb112e7dcb39d8659dcc8d19'
    assert blob(run) == '5bd9402b52dbdc9266eb1ea138f4ab22e35afcc5'
    # Keep the full upstream checks. Repin product tree, SDK and declaration only.
    old = 'ddb72f3009c072cca8b33eaa9d4c8302ac427ea4'
    b = once(builds.read_text(), '12a17f894d5b582d1f89dcb16bc2b49a3b005da7', BASE)
    assert b.count('10.0.404') == 2
    b = once(b, old, tree).replace('10.0.404', '10.0.403')
    (recipe / builds.name).write_text(b)
    shutil.copyfile(confirm, recipe / confirm.name)
    shutil.copyfile(__file__, recipe / 'factors.py')
    r = once((HERE / 'measure.py').read_text(), '__BASE_TREE__', tree)
    (effect / run.name).write_text(r)
    for path in (recipe / builds.name, recipe / confirm.name, effect / run.name):
        compile(path.read_text(), str(path), 'exec')
    shutil.copyfile(HERE / 'factors.patch', OUT / 'factors.patch')
    (OUT / 'inputs-factors.json').write_text(json.dumps(dict(base=BASE, tree=tree, changes=TARGET,
        broad=False, regex='RB', strings='SB', driver=os.environ['GITHUB_SHA']), indent=2))


def verify_text():
    verify_source()
    sem = OUT / 'semantic'
    split = '\ud83d\ude00'
    subjects = dict(empty='', bmp='汉\0e\u0301\ud7ff\ue000', pair='😀', lone='\ud800A\udfff',
                    split=split, mixed='x😀'+split+'\0\udfff', reverseBoundary='\ude00\ud83d',
                    last='x'*63+'😀\0', wide='汉'*31+split)
    oracle = {}
    def units(s):
        return s.encode('utf-16-be', 'surrogatepass')
    def points(s):
        return [units(c).hex() for c in s]
    for name, text in subjects.items():
        size = len(units(text)) // 2
        keys = [-2**63, -2**32, *range(-size-1, size+2), 2**32, 2**63-1]
        offsets = [len(units(text[:i]))//2 if 0 <= i <= len(text) else -1 for i in keys]
        at = []
        for i in keys:
            try:
                at.append(units(text[i]).hex())
            except IndexError:
                at.append('IndexError')
        oracle[name] = dict(length=len(text), keys=keys, offsets=offsets, at=at,
                            forward=points(text), reverse=points(text[::-1]),
                            middle=points(text[1:-1]), step=points(text[::2]))
    verify('text', oracle)


def verify_maps():
    verify_source()
    sem = OUT / 'semantic'
    subjects = dict(empty='', bmp='汉\0e\u0301\ud7ff\ue000', pair='😀', lone='\ud800A\udfff', split='\ud83d\ude00')
    oracle = {}
    for name, text in subjects.items():
        pattern = re.compile('.*?')
        width = lambda s: len(s.encode('utf-16-be', 'surrogatepass')) // 2
        oracle[name] = dict(length=len(text), indices=[width(text[:n]) for n in range(len(text)+1)],
                            endpos=pattern.match(text, -2).endpos,
                            pieces=[s.encode('utf-16-be', 'surrogatepass').hex() for s in pattern.findall(text)])
    verify('map', oracle)


def verify(kind, oracle):
    report = {}
    for profile in ('out', 'codec'):
        records = {arm: json.loads((OUT / 'semantic' / f'{kind}-{arm}-{profile}.json').read_text()) for arm in ARMS}
        assert all(r['proof'].keys() == oracle.keys() for r in records.values())
        if kind == 'text':
            for method in ('Length','OffsetOf','At'):
                for left,right in (('A','S'),('R','B')):
                    assert records[left]['methods'][method] != records[right]['methods'][method]
        for name, ref in oracle.items():
            rows = {arm: records[arm]['proof'][name] for arm in ARMS}
            fast = {}
            if kind == 'map':
                fast = {arm: row.pop('fast') for arm,row in rows.items()}
                assert fast == {arm: arm in 'RB' and name in ('empty','bmp') for arm in ARMS}
            report[profile + '/' + name] = dict(fast=fast, records=rows, oracle=ref,
                cp_equal={arm: row == ref for arm,row in rows.items()},
                same=all(row == rows['A'] for row in rows.values()))
    (OUT / (kind+'-compatibility.json')).write_text(json.dumps(report,indent=2))
    for key, item in report.items():
        assert item['same'], key
        expected = not (kind == 'map' and key.endswith('/split'))
        assert all(x == expected for x in item['cp_equal'].values()), key


def memory(tasks, trial, witness):
    """Post-timing probes. Directory process allocated bytes; independent resident worker HWM."""
    from project_cost import allocation_record
    result = {}
    for case, args in tasks.items():
        root, _, report, jobs, doc, expected, originals, _ = args
        for mode, agents in jobs.items():
            for arm in ARMS:
                key = mode+'-'+arm
                report['observations'][key]['mapped'] = witness(agents[arm],root,doc,expected,args[1]/key)
        alloc = {a: [] for a in ARMS}
        rss = {mode: {a: [] for a in ARMS} for mode in jobs} if doc is None else {}
        for arm in 'ARSBBSRASBARRABS':
            command, mode, env, inner = jobs['standalone'][arm]
            assert mode == 'standalone' and len(command) >= 1 and not any(k.startswith('RYUPY_') for k in env)
            with tempfile.TemporaryDirectory(dir=TEMP) as td:
                target = Path(td) / 'stats.json'
                assert not list(target.parent.iterdir())
                trial((command, mode, dict(env, RYUPY_STATS=str(target)), inner), root, doc, expected)
                alloc[arm].append(allocation_record(target))
            for mode in rss:
                sample = trial(jobs[mode][arm], root, doc, expected, True)
                rss[mode][arm].append(sample['after_work']['worker']['VmHWM_KiB'])
        med = statistics.median
        total = {arm: med(r['alloc_bytes'] for r in alloc[arm]) for arm in ARMS}
        guards = {'alloc_'+arm: total[arm] <= total['A'] * 1.02 for arm in 'RSB'}
        guards['alloc_B_R'] = total['B'] <= total['R'] * 1.02
        for mode, values in rss.items():
            for arm in 'RSB':
                guards[mode+'_'+arm] = med(values[arm]) <= max(med(values['A']) * 1.10, med(values['A']) + 2048)
        result[case] = dict(directory_allocations=alloc, median_alloc_bytes=total,
            worker_hwm_kib=rss, memory_guards=guards, timing=False)
    (OUT / 'memory-factors.json').write_text(json.dumps(result, indent=2))
    assert all(all(r['memory_guards'].values()) for r in result.values()), 'memory regression'


if __name__ == '__main__':
    assert sys.argv[1:] == ['stage'] and __debug__
    stage()

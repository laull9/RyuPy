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
TARGET = {
    'runtime/RyuPy.Runtime/PyText.cs': '3659679810ea665362d2120f4f08ff9bf6b1dfea',
    'runtime/RyuPy.Runtime/RyuPy.Runtime.csproj': '99ef784ebc35010843db823986ed3212a7041152',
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
    subprocess.run(['git', 'apply', '--whitespace=error', str(HERE / 'strings.patch')], cwd=cand, check=True)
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
        shutil.copyfile(HERE / 'TextProof.cs.txt', tests / 'StringOnlyProofTests.cs')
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
    shutil.copyfile(__file__, recipe / 'string_check.py')
    r = once(run.read_text(), old, tree)
    r = once(r, 'from confirm import BATCH', 'import string_check\nfrom confirm import BATCH')
    r = once(r, '    selftest()', '    selftest()\n    string_check.verify_text()')
    r = once(r, 'coordinates=arm == "B"', 'coordinates=False, string_only=arm == "B"')
    r = once(r, '            for root, _, record,', '            string_check.memory(tasks, trial)\n            for root, _, record,')
    # Only the high-value standalone workloads: 2 cases x 2 builds x 72 fresh CP/A/B trials each.
    r = once(r, 'MODES = ("standalone", "onefile")', 'MODES = ("standalone",)')
    r = once(r, 'CAP, BUDGET = 288, 900', 'CAP, BUDGET = 144, 900')
    (effect / run.name).write_text(r)
    for path in (recipe / builds.name, recipe / confirm.name, effect / run.name):
        compile(path.read_text(), str(path), 'exec')
    shutil.copyfile(HERE / 'strings.patch', OUT / 'strings.patch')
    (OUT / 'inputs-strings.json').write_text(json.dumps(dict(base=BASE, tree=tree, changes=TARGET,
        broad=False, regex_only=False, candidate_strings=True, driver=os.environ['GITHUB_SHA']), indent=2))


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
    report, allocations = {}, {}
    for profile in ('out', 'codec'):
        records = [json.loads((sem / f'{arm}-{profile}.json').read_text()) for arm in 'AB']
        a, b = [r['proof'] for r in records]
        for label in ('ascii', 'bmp', 'pair', 'lone', 'split'):
            rows = [[x / 256 for x in r['allocated'][label]] for r in records]
            assert all(len(row) == 5 and min(row) > 0 for row in rows)
            med_a, med_b = map(statistics.median, rows)
            allocations[profile + '/' + label] = dict(jit_only=True, units=525, warmup=1024,
                operations='Length,OffsetOf(518),At(518),At(-1)', iterations=256,
                A=rows[0], B=rows[1], delta=med_b-med_a, max_observed_delta=max(rows[1])-min(rows[0]))
        assert a.keys() == b.keys() == oracle.keys()
        for key in ('Length', 'OffsetOf', 'At'):
            assert records[0]['methods'][key] != records[1]['methods'][key], key
        for name, ref in oracle.items():
            report[profile + '/' + name] = dict(A=a[name], B=b[name], oracle=ref,
                A_eq_CP=a[name] == ref, B_eq_CP=b[name] == ref, A_eq_B=a[name] == b[name])
    (OUT / 'text-compatibility.json').write_text(json.dumps(report, indent=2))
    (OUT / 'text-jit-alloc.json').write_text(json.dumps(allocations, indent=2))
    for key, item in report.items():
        assert item['A_eq_B'] and item['A_eq_CP'] and item['B_eq_CP'], key


def memory(tasks, trial):
    """Post-timing probes. Directory process allocated bytes; independent resident worker HWM."""
    from project_cost import allocation_record
    result = {}
    for case, args in tasks.items():
        root, _, report, jobs, doc, expected, originals, _ = args
        alloc = {'A': [], 'B': []}
        rss = {mode: {'A': [], 'B': []} for mode in jobs} if doc is None else {}
        for arm in 'ABBABAAB':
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
        total = {arm: med(r['alloc_bytes'] for r in alloc[arm]) for arm in 'AB'}
        guards = {'alloc': total['B'] <= total['A'] * 1.02}
        for mode, values in rss.items():
            guards[mode] = med(values['B']) <= max(med(values['A']) * 1.10, med(values['A']) + 2048)
        result[case] = dict(directory_allocations=alloc, median_alloc_bytes=total,
            worker_hwm_kib=rss, memory_guards=guards, timing=False)
    (OUT / 'memory-strings.json').write_text(json.dumps(result, indent=2))
    assert all(all(r['memory_guards'].values()) for r in result.values()), 'memory regression'


if __name__ == '__main__':
    assert sys.argv[1:] == ['stage'] and __debug__
    stage()

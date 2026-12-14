"""Extra identity and per-ID receipts only. Never substitutes for either live project gate."""
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
TEST = ROOT / 'tests'
sys.path.insert(0, str(TEST))
from fetch_projects import download, extract, read_manifest
from project_gate_contract import audit_sources, load_inputs, stderr_matches

BASE = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
CODE = {
    'runtime/RyuPy.Runtime/PyBaseObjectMethods.cs': 'de57dcbd1e7bca39c4cc37b685851d9c05647907',
    'runtime/RyuPy.Runtime/PyHash.cs': '7d0c265e461c4cfe6c08eaaf028304a4b7cf4784',
    'runtime/RyuPy.Runtime/PyOrdinaryClassFinalize.cs': '971f782b5d7b3ddd006a3bb928bbf3350ae38cf5',
}
NEW = {'.github/workflows/legacy-eq-preserve.yml', 'tests/validation/legacy_eq_preserve/check.py'}
GUARD = {'.github/workflows/legacy-clean-guard.yml', 'tests/validation/legacy_clean_guard/cases.json',
         'tests/validation/legacy_clean_guard/run.py'}
MATRIX = {'.github/workflows/legacy-guard-preserve.yml', 'tests/validation/legacy_guard_preserve/check.py'}
PRESERVE = set('sortedcontainers toml tomli docopt pyfiglet tabulate texttable markdown chardet wcwidth colorama termcolor binaryornot progress'.split())
OTHER = set('six pyparsing attrs networkx python-dateutil click'.split())


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def identity():
    head = os.environ['GITHUB_SHA']
    original = '02ad702e49082a5413cd491ab56f2e5be451bad8'
    prior = 'bdbc8c057bf582d84366575e75e8adee16a78b54'
    guarded = '659034a0fdb336ac48a39e5ba50b6002ff18c4d0'
    assert git('rev-parse', guarded+'^{tree}') == '9a46977128737011fb3141991809c6674bbf056d'
    assert git('rev-parse', prior+'^{tree}') == '45e0d0041d4c56811e8e6a363f31b55de594e7fa'
    for rev, parent in [(head,guarded),(guarded,prior),(prior,original),(original,BASE)]:
        assert git('rev-list','--parents','-1',rev).split() == [rev,parent]
    def delta(parent, rev):
        return set(git('diff','--name-status','--no-renames',parent,rev).splitlines())
    assert delta(guarded,head)=={'A\t'+p for p in MATRIX}
    assert delta(prior,guarded)=={'M\truntime/RyuPy.Runtime/PyBaseObjectMethods.cs'} | {'A\t'+p for p in GUARD}
    assert delta(original,prior)=={'M\t'+p for p in NEW}
    assert git('rev-parse','HEAD:runtime')==git('rev-parse',guarded+':runtime')
    assert git('rev-parse','HEAD:crates')==git('rev-parse',guarded+':crates')
    assert git('rev-parse', BASE + '^{tree}') == '4a05de4739eb8d2a52eb5bf713fd090f059b1d5e'
    assert not git('status', '--porcelain=v1', '--untracked-files=all')
    diff = git('diff', '--no-renames', '--name-status', BASE, 'HEAD').splitlines()
    assert set(diff) == {'M\t'+p for p in CODE} | {'A\t'+p for p in (NEW | GUARD | MATRIX)}, diff
    for name, blob in CODE.items():
        assert git('rev-parse', 'HEAD:'+name) == git('hash-object', name) == blob
    paths = set(CODE) | NEW | GUARD | MATRIX | set(git('ls-files', 'tests/projects').splitlines()) | {
        'tests/run_projects_gate.py', 'tests/run_projects_onefile.py', 'tests/project_gate_contract.py',
        'tests/run_projects_baseline.py', 'tests/pinned-python.txt', 'tests/fetch_projects.py',
        'crates/ryupy-e2e/src/bin/projects.rs', 'crates/ryupy-driver/tests/class_if.rs', 'Cargo.lock'}
    return dict(head=head, guarded=guarded, tree=git('rev-parse', 'HEAD^{tree}'), base=BASE,
                files={p: sha(ROOT / p) for p in sorted(paths)})


def fetch(store):
    # Use committed lock URLs; upstream metadata cannot rewrite the tracked lock.
    dist = store / '_dist'
    dist.mkdir(parents=True)
    required = set(read_manifest())
    for line in (TEST / 'projects/lock.tsv').read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        name, version, archive, expected, url = line.split('\t')
        if (name, version) not in required:
            continue
        assert url.startswith('https://files.pythonhosted.org/') and Path(archive).name == archive
        for attempt in range(3):
            try:
                digest = download(url, dist / archive)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(3)
        assert expected == digest, archive
        extract(dist / archive, store / (name + '-' + version))
    _, rows = load_inputs(ROOT)
    audit_sources(ROOT, store, rows)


def require(summary, rows, mode):
    assert summary['mode'] == mode and summary['valid'] is True
    assert summary['denominator'] == summary['cp_passed'] == len(rows) == 20
    assert {r['id'] for r in rows} == PRESERVE | OTHER and len(PRESERVE) == 14
    assert summary['counts'] == Counter(r['status'] for r in rows)
    if mode == 'default-jit':
        assert summary['preserve_pass'] is True and summary['protected_lost'] == []
        assert all(r['run_id'] == summary['run_id'] for r in rows)
    else:
        assert mode == 'native-aot-onefile' and all(r['cp_passed'] is True for r in rows)
    assert all(r['mode'] == mode for r in rows)
    native = {r['id'] for r in rows if r['status'] == 'native'}
    assert summary['native'] == len(native) and not PRESERVE - native, sorted(PRESERVE - native)
    return dict(preserved=sorted(PRESERVE), extra=sorted(native - PRESERVE),
                other_status={r['id']: r['status'] for r in rows if r['id'] in OTHER})


def selftest():
    for mode in ('default-jit', 'native-aot-onefile'):
        rows = [dict(id=k, status='native' if k in PRESERVE else 'unsupported', cp_passed=True,
                     run_id='x', mode=mode) for k in sorted(PRESERVE | OTHER)]
        s = dict(mode=mode, valid=True, denominator=20, cp_passed=20, native=14,
                 counts={'native': 14, 'unsupported': 6}, preserve_pass=True, protected_lost=[], run_id='x')
        require(s, rows, mode)
        for mutation in ('replace', 'duplicate', 'missing', 'cp', 'invalid', 'arm'):
            a, b = dict(s), copy.deepcopy(rows)
            if mutation == 'replace':
                for row in b:
                    if row['id'] == 'markdown':
                        row['status'] = 'unsupported'
                    if row['id'] == 'click':
                        row['status'] = 'native'
            if mutation == 'duplicate':
                b[0]['id'] = b[1]['id']
            if mutation == 'missing':
                b.pop()
            if mutation == 'cp':
                a['cp_passed'] = 19
            if mutation == 'invalid':
                a['valid'] = False
            if mutation == 'arm':
                b[0]['run_id'], b[0]['cp_passed'] = 'other', False
            try:
                require(a, b, mode)
            except AssertionError:
                continue
            raise AssertionError(mutation)


def read(path):
    return json.loads(path.read_bytes())


def check_trx(trx):
    # Exact ordinary-suite receipt from 49230800265. These three are not passes;
    # the dedicated fresh-process and historical ABI gates still have to execute them.
    assert not any(os.environ.get(k) for k in ('RYUPY_TEXTWRAP_INIT_SCENARIO',
                   'RYUPY_TRACE_BASELINE_DLL', 'RYUPY_RECORDS_DEV_BASELINE_DLL'))
    abi = '旧 ABI 比对需要明确指定历史构建 DLL；专用 S1 CI 必须提供并禁止跳过。'
    expected = {
        '2de7e8bb-feab-71b7-4684-a6d34d7ea12c': (
            'PyTextDedentInitializationTests.FreshProcessContract',
            '须由dedent专用门逐场景启动fresh进程；普通make check不代签首次初始化。'),
        '22a76358-0077-c0e3-c1e6-0d8eaa9e291d': (
            'PyTraceStateArtifactTests.ProducedAssemblyPreservesEveryBaselinePublicSignature', abi),
        'a6921f7c-c168-b5e7-968c-14ae9684133f': (
            'PyTraceStateArtifactTests.PinnedRecordsDevPublicAbiProvesNinePreexistingAdditions', abi),
    }
    tests = trx.findall('.//{*}UnitTestResult')
    definitions = trx.findall('.//{*}UnitTest')
    entries = trx.findall('.//{*}TestEntry')
    assert len(tests) == len(entries) == len(definitions) == 3844
    defs = {d.attrib['id']: d for d in definitions}
    links = {e.attrib['testId']: e.attrib['executionId'] for e in entries}
    assert len(defs) == len(links) == len({t.attrib['testId'] for t in tests}) == len(tests)
    assert len(set(links.values())) == len(tests)
    inventory = '\n'.join(sorted(t.attrib['testId']+' '+t.attrib['testName'] for t in tests))
    assert hashlib.sha256(inventory.encode()).hexdigest() == 'e9d85a61b6bbe8a00e7f143ccd030317e12dbb8e651ce7e5c3ab72b97ed9b742'
    skipped = {}
    for t in tests:
        key, name = t.attrib['testId'], t.attrib['testName']
        assert defs[key].attrib['name'] == name
        assert links[key] == t.attrib['executionId'] == defs[key].find('{*}Execution').attrib['id']
        if key not in expected:
            assert t.get('outcome') == 'Passed', name
            continue
        label, reason = expected[key]
        method = defs[key].find('{*}TestMethod')
        assert name == 'RyuPy.Runtime.Tests.' + label == method.attrib['className']+'.'+method.attrib['name']
        assert t.get('outcome') == 'NotExecuted', name
        assert [e.text for e in t.findall('./{*}Output/{*}ErrorInfo/{*}Message')] == [reason], name
        skipped[key] = {'name': name, 'reason': reason}
    assert skipped.keys() == expected.keys()
    summary, = trx.findall('.//{*}ResultSummary')
    counters, = summary.findall('{*}Counters')
    assert summary.get('outcome') == 'Completed'
    # VSTest records NotExecuted on individual results but reports notExecuted=0.
    assert counters.get('total') == '3844' and counters.get('passed') == counters.get('executed') == '3841'
    assert counters.get('failed') == '0'
    assert all(v == '0' for k, v in counters.attrib.items() if k not in ('total', 'passed', 'executed'))
    return {'total': len(tests), 'passed': len(tests)-len(skipped), 'dedicated_not_run': skipped}


def verify(out):
    head = os.environ['GITHUB_SHA']
    assert read(out / 'identity.json') == identity()
    j, o = out / 'jit', out / 'onefile'
    js, osum = read(j / 'summary.json'), read(o / 'summary.json')
    jr, of = read(j / 'matrix.json'), osum['results']
    jm, om = read(j / 'run.json'), read(o / 'run.json')
    assert jm['candidate']['head'] == om['head'] == head and jm['candidate']['status'] == ''
    assert jm['completed'] is True and jm['run_id'] == js['run_id'] and om['sdk'] == '10.0.403'
    assert read(j / 'sources.json') == om['sources']
    evidence = {'head': head, 'promotion': False, 'live_foreign': 'not evaluated'}
    evidence['jit'] = require(js, jr, 'default-jit')
    evidence['onefile'] = require(osum, of, 'native-aot-onefile')
    cli = Path(os.environ['CARGO_TARGET_DIR']) / 'debug/ryupy'
    runner = cli.with_name('projects')
    runtime = ROOT / 'runtime/RyuPy.Runtime/bin/Release/net10.0/RyuPy.Runtime.dll'
    assert om['tools'][str(cli.resolve())] == sha(cli)
    assert str(runner.resolve()) in jm['tools'] and str(runtime.resolve()) in jm['tools']
    for folder, rows in ((j, jr), (o, of)):
        for row in rows:
            k = row['id']
            case = folder / k
            d = case if folder == j else case / 'evidence'
            cp = read(d / 'cp.json')
            assert cp['exit'] == 0 and cp['failure'] is None and cp['raw_streams_complete']
            if folder == j:
                run = read(d / 'runner.json')
                assert run['command'][0] == str(runner.resolve()) and run['exit'] == 0 and not run['failure']
                product = case / 'native' / k
                arm = 'jit'
            else:
                build = read(d / 'build.json')
                assert build['command'][0:3] == [str(cli.resolve()), '--native', 'build']
                assert '--onefile' in build['command'] and build['failure'] is None
                product, arm = d, 'native'
            if row['status'] != 'native':
                continue
            if folder == j:
                dist = product / 'jit-product'
                dll, = dist.rglob('RyuPy.Runtime.dll')
                assert sha(dll) == sha(runtime)
                assert not any(f.name.lower().startswith('libpython') or f.name.lower() in
                               ('ryupy-cpython.json','cpython-provider.json') for f in dist.rglob('*'))
            else:
                assert build['exit'] == row['build_exit'] == row['runtime_exit'] == 0
                assert read(d / 'native.json')['exit'] == 0
            assert (product / (arm+'.stdout')).read_bytes() == (d / 'cp.stdout').read_bytes()
            assert stderr_matches((product / (arm+'.stderr')).read_bytes(), (d / 'cp.stderr').read_bytes())
    evidence['runtime_tests'] = check_trx(ET.parse(out / 'runtime.trx'))
    (out / 'verdict.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(json.dumps(evidence))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    selftest()
    cmd, root = sys.argv[1:]
    out = Path(root)
    assert sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == 'cpython'
    if cmd == 'prepare':
        (out / 'identity.json').write_text(json.dumps(identity(), indent=2))
        fetch(out.parent / 'store')
    elif cmd == 'verify':
        verify(out)
    else:
        raise ValueError(cmd)

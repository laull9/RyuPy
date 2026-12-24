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

PRESERVE = set('sortedcontainers toml tomli docopt pyfiglet tabulate texttable markdown chardet wcwidth colorama termcolor binaryornot progress'.split())
OTHER = set('six pyparsing attrs networkx python-dateutil click'.split())


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


BASE = 'a17ec89c90b91d9bec7f236b732838fd93273b20'
TREE = 'e3550bb368d6487754c1b94e80d7e5e31b7527ed'
HARNESS = {'.github/workflows/combined-frozen20.yml', 'tests/validation/combined_frozen20/check.py'}
PINS = {
    "tests/project_gate_contract.py": "060599f3f890d4216612e64908706b329e376931",
    "tests/run_projects_baseline.py": "57c41e731fa40962ae175e39570dbc712ef22d04",
    "tests/fetch_projects.py": "c75f17a0252ed4443a427282f266302dbe50750c",
    "tests/projects/lock.tsv": "ab7ab6b78f952ca41fb2036e971ec9281bff04d4",
    "crates/ryupy-e2e/src/bin/projects.rs": "c97715ded734bfc80bace0c10a26b175fabfbd93",
    "tests/run_projects_gate.py": "cddd787b312ba0a93517d546e99526a0e5d3f411",
    "tests/run_projects_onefile.py": "281fb7715182dd1703339ace88a7910d78644f76",
    "tests/pinned-python.txt": "28d9a01b1faabb66c0b96a3a32018cf52f6bc077",
    "tests/projects/protected.json": "c8b883696cb60ccc92da732d0f48e3ec85d46f05"
}


def identity():
    head = os.environ['GITHUB_SHA']
    assert git('rev-list', '--parents', '-1', head).split() == [head, BASE]
    assert git('rev-parse', BASE + '^{tree}') == TREE
    assert git('rev-parse', 'HEAD:runtime') == git('rev-parse', BASE + ':runtime')
    assert git('rev-parse', 'HEAD:crates') == git('rev-parse', BASE + ':crates')
    delta = set(git('diff', '--name-status', '--no-renames', BASE, head).splitlines())
    assert delta == {'A\t' + p for p in HARNESS}, delta
    assert not git('status', '--porcelain=v1', '--untracked-files=all')
    for path, expected in PINS.items():
        assert git('rev-parse', 'HEAD:' + path) == git('hash-object', path) == expected, path
    paths = set(PINS) | HARNESS | set(git('ls-files', 'tests/projects').splitlines()) | {'Cargo.lock'}
    return dict(head=head, product=BASE, tree=git('rev-parse', 'HEAD^{tree}'), product_tree=TREE,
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
    # The independently demonstrated Click result must survive combined-product integration.
    assert all('click' in evidence[m]['extra'] for m in ('jit', 'onefile')), evidence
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
            if k == 'click':
                assert (product / (arm+'.stderr')).read_bytes() == (d / 'cp.stderr').read_bytes()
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

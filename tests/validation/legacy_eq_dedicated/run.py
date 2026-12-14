"""Run only the three deliberately skipped facts, on two pristine products."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

pins = {"history":"bd5d7dbe1f09bd3ba649e9b1c1928845784e4fe8","dev":"81758bb477729aee4636f2ca6d6b0815b949849a","stock":"0d4f1318def0d1957ccb9b645fe4b13328dd5eef","candidate":"bdbc8c057bf582d84366575e75e8adee16a78b54"}
trees = dict(history='aff0fc2cf409551b5287c638cefe131a1ddd0e1f',
             stock='4a05de4739eb8d2a52eb5bf713fd090f059b1d5e',
             candidate='45e0d0041d4c56811e8e6a363f31b55de594e7fa')
inputs = {
    'runtime/RyuPy.Runtime.Tests/PyTextDedentInitializationTests.cs': '5f01e596cf9060f8a415b5d51432e5672a63235a',
    'runtime/RyuPy.Runtime.Tests/PyTraceStateArtifactTests.cs': 'b9788fce3fa9396b2f45c15201b51b12e70f24a7',
    'runtime/RyuPy.Runtime.Tests/PyRecordsGuardAbiContractTests.cs': '1bcb9a6f1b3091dc3c095a7fbc74c48b0b6d348f',
    'tests/perf/generator-product/prepare_abi_baseline.py': 'ba821d1cbeed0412064a78ceb4fa8524a320df81',
}
scenarios = 'stock_metadata compile flags_value flags_object signature_names signature_kinds signature_defaults defaults source_success source_retry'.split()
scenarios += ['backend'+n for n in '_compile _compiler _parser _cache _cache2 _MAXCACHE _MAXCACHE2 _compile_template'.split()]
prefix = 'RyuPy.Runtime.Tests.'
fresh = {'2de7e8bb-feab-71b7-4684-a6d34d7ea12c':prefix+'PyTextDedentInitializationTests.FreshProcessContract'}
abi = {'22a76358-0077-c0e3-c1e6-0d8eaa9e291d':prefix+'PyTraceStateArtifactTests.ProducedAssemblyPreservesEveryBaselinePublicSignature',
       'a6921f7c-c168-b5e7-968c-14ae9684133f':prefix+'PyTraceStateArtifactTests.PinnedRecordsDevPublicAbiProvesNinePreexistingAdditions'}
e = Path('evidence').resolve()
tmp = Path(os.environ['RUNNER_TEMP']) / 'isolated-build'
dll = 'RyuPy.Runtime.dll'
pids = set()
artifacts = {}
errors = []


def git(root, *args):
    return subprocess.check_output(['git', '-C', root, *args], text=True).strip()


def check():
    assert git('gate', 'rev-parse', 'HEAD') == os.environ['GITHUB_SHA']
    assert git('gate', 'rev-parse', 'HEAD^') == pins['candidate']
    assert set(git('gate','diff','--name-status','HEAD^','HEAD').splitlines()) == {
        'A\t.github/workflows/legacy-eq-dedicated.yml','A\ttests/validation/legacy_eq_dedicated/run.py'}
    for name, pin in pins.items():
        assert git(name, 'rev-parse', 'HEAD') == pin
        tree = git(name, 'rev-parse', 'HEAD^{tree}')
        print(name, pin, tree)
        if name in trees:
            assert trees[name] == tree
        assert not git(name, 'status', '--porcelain', '--untracked-files=all')
    for name in ['candidate','stock']:
        for path, blob in inputs.items():
            assert git(name, 'hash-object', path) == blob
    assert git('candidate','rev-parse','HEAD:runtime/RyuPy.Runtime.Tests') == git('stock','rev-parse','HEAD:runtime/RyuPy.Runtime.Tests')


def run(*cmd, **env):
    print(cmd, env)
    subprocess.run(cmd, check=True, env=dict(os.environ, **env), timeout=300)


def archive(name, path):
    dest = e / name / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dest)
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    artifacts[str(path)] = h
    print(name, path, h)
    return path


def verify_trx(path, expected, scenario):
    root = ET.parse(path).getroot()
    summary = root.find('{*}ResultSummary')
    assert summary.get('outcome') == 'Completed'
    counters = summary.find('{*}Counters').attrib
    assert {k:int(v) for k,v in counters.items() if int(v)} == dict.fromkeys(['passed','executed','total'],len(expected))
    results = root.findall('.//{*}UnitTestResult')
    assert len(results) == len(expected)
    assert {r.get('testId'):r.get('testName') for r in results} == expected
    assert all(r.get('outcome') == 'Passed' for r in results)
    if scenario:
        marks = re.findall(r'FRESH_OK (\S+) pid=(\d+)', path.read_text())
        assert len(marks) == 1 and marks[0][0] == scenario and marks[0][1] not in pids
        pids.add(marks[0][1])


def facts(arm, project, runtime, scenario=None):
    out = e / arm
    name = scenario or 'abi'
    env = dict(RYUPY_TEXTWRAP_INIT_SCENARIO=scenario) if scenario else dict(
        RYUPY_TRACE_BASELINE_DLL=str(history), RYUPY_RECORDS_DEV_BASELINE_DLL=str(dev),
        RYUPY_TRACE_CANDIDATE_DLL=str(runtime), RYUPY_TRACE_EVIDENCE_DIR=str(out))
    expected = fresh if scenario else abi
    try:
        run('dotnet', 'test', project, '-c', 'Release', '--no-build', '--no-restore', '--filter',
            '|'.join('FullyQualifiedName='+n for n in expected.values()),
            '--logger', 'trx;LogFileName='+name+'.trx', '--results-directory', str(out), **env)
        verify_trx(out / (name+'.trx'), expected, scenario)
    except Exception as ex:
        errors.append((arm,name,repr(ex)))
        print('FAIL',errors[-1])


def compare(arm):
    a,b = [json.loads((e / arm / n).read_text()) for n in ('baseline-abi.json','records-dev-abi.json')]
    assert a['baseline'] == b['baseline'] == str(history) and b['dev'] == str(dev)
    assert a['signatures'] == b['baselineSignatures'] == 1659 and not b['probePresent']
    assert a['removed'] == b['removed'] == []
    assert len(b['devAdditions']) == 9 and b['devAdditions'] == a['recordsDevAdditions']
    assert sorted(a['expectedAdditions']) == sorted(a['added'])
    assert sorted(a['actual']) == sorted(a['expected'])
    assert len(set(a['actual'])) == len(a['actual']) == a['candidateSignatures']
    assert len(set(b['actual'])) == len(b['actual']) == b['devSignatures']
    assert set(a['actual']) - set(b['actual']) == set(a['generatorSumAdditions']+a['recordsGuardAdditions']+a['recordsProbeAdditions'])
    assert set(b['actual']) < set(a['actual']) and len(a['actual']) == len(b['actual']) + 11
    print(arm,'signatures',a['signatures'],b['devSignatures'],a['candidateSignatures'])
    return sorted(a['actual']),sorted(b['actual'])


check()
assert len(set(scenarios)) == len(scenarios) == 18
assert not any(k.startswith('RYUPY_') for k in os.environ)
run(sys.executable, '-IB', 'candidate/tests/perf/generator-product/prepare_abi_baseline.py',
    '--source', 'dev', '--evidence', str(tmp/'dev'))
manifest = tmp / 'dev/manifest.json'
shutil.copyfile(manifest, e/'dev.json')
m = json.loads(manifest.read_text())
dev = archive('dev', Path(m['dll']))
assert artifacts[str(dev)] == m['sha256'] and m['commit'] == pins['dev']
run('dotnet','build','history/runtime/RyuPy.Runtime/RyuPy.Runtime.csproj','-c','Release',
    '--artifacts-path',str(tmp/'history'),'-nologo','-v','q')
history = archive('history', tmp/'history/bin/RyuPy.Runtime/release'/dll)
for arm in ('stock','candidate'):
    project = arm+'/runtime/RyuPy.Runtime.Tests/RyuPy.Runtime.Tests.csproj'
    run('dotnet','build',project,'-c','Release','-nologo','-v','q')
    folder = Path(project).resolve().parent/'bin/Release/net10.0'
    runtime = archive(arm,folder/dll)
    assert runtime.read_bytes() == (Path(arm)/'runtime/RyuPy.Runtime/bin/Release/net10.0'/dll).read_bytes()
    archive(arm,folder/'RyuPy.Runtime.Tests.dll')
    facts(arm,project,runtime)
    for scenario in scenarios:
        facts(arm,project,runtime,scenario)
check()
for path,digest in artifacts.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
(e/'products.json').write_text(json.dumps(artifacts,indent=2))
print('errors',errors)
assert compare('stock') == compare('candidate')
assert len(pids) == 36 and not errors
print('40/40 passed; 36 fresh hosts; no project retest, no promotion')

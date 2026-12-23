"""真实 PE 差分。验证实际输入、程序集、构建记录；运行时不保留 Python 源或搜索路径。"""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
PREV = runpy.run_path(str(HERE.parent / 'ordered_sibling' / 'check.py'))
SCENARIOS = ('ordinary', 'positive', 'repeat', 'absent', 'hook')
HEAD = 'left\nlast\n'
RESULTS = {
    'ordinary': (0, '9\n', ''),
    'positive': (0, HEAD + 'True 10 30 20\n', ''),
    'repeat': (0, HEAD + 'True 10 10 20\n', ''),
    'absent': (1, HEAD, "AttributeError: module 'pkg.last' has no attribute 'missing'"),
    'hook': (1, HEAD, "TypeError: 'int' object is not callable"),
}
REFUSAL = 'NotImplementedError: ordered sibling requires a plain native instance import'


def checks(name, log):
    if name == 'default':
        PREV['check_cli'](log)
        for line in log.splitlines():
            r = json.loads(line)
            if r['reason'] == 'compiler-artifact' and 'ordered-sibling-pe' in r['features']:
                raise ValueError('默认构建意外启用 PE 合同')
    elif name == 'pe':
        PREV['check_tests'](log, {'ordered_sibling_tests::pe::' + n for n in (
            'only_the_original_graph_can_issue_an_ordered_pe', 'generate_source_bound_images')})
    elif name == 'managed':
        root = ET.fromstring(log)
        cases = root.findall('./{*}Results/{*}UnitTestResult')
        expected = Counter({
            'CycleMutationHasActualInsertionOrder': 2,
            'LiveReReadsBothTheImportedObjectAndItsCurrentAttribute': 1,
            'ExplicitReadsNamesAndValuesOneByOne': 2,
            'ImplicitTakesKeysOnlyAndThenReadsValues': 1,
            'ExplicitInvalidOrMissingItemPreservesPrefix': 2,
            'UnsupportedProtocolDeniesBeforeFirstPublication': 4,
            'SameDictDifferentCodeAndUncachedContextDeniedBeforeImport': 1,
            'FailedGenerationCannotUseNewDictionaryOrLeaveOldContextActive': 1,
            'SourceBodyCannotSwitchRegistrationBeforePublication': 2,
            'OriginFailuresDoNotPublish': 5,
            'PackageRootMayConsumeSiblingDuringItsOwnInitialization': 1,
            'HookAddedBetweenReadsCannotSilentlyChangeDispatch': 1,
            'OrderedPublicSignatureIsExactAndUnique': 1,
            'ProducedAssemblyHasOnlyApprovedV1BridgesAndNoCoreInitializers': 1,
            'OrderedGeneratedImagesAndMutations': 1,
        })
        labels = [case.attrib['testName'] for case in cases]
        ran = Counter(s.partition('(')[0].rsplit('.', 1)[-1] for s in labels)
        if (len(set(labels)) != 26 or ran != expected or any(c.attrib['outcome'] != 'Passed' for c in cases)
                or root.find('./{*}ResultSummary').attrib['outcome'] not in ('Completed', 'Passed')):
            raise ValueError(('托管测试不完整', sorted(labels), ran, expected))
        print('精确核验 26 项：', sorted(labels))
    else:
        raise ValueError(name)


def sources(name):
    if name == 'ordinary':
        return {'main.py': 'import pkg\nprint(pkg.n)\n', 'pkg/__init__.py': 'n = 9\n'}
    core = 'import re\nbefore = re\nfrom .left import *\nmid = re\nfrom .last import *\nafter = re\nlate = label\n'
    if name == 'repeat':
        core += 'from .left import *\nafter = re\n'
    exports = {'hook': '__getattr__ = 7', 'absent': "__all__ = ['re', 'missing']"}.get(name, "__all__ = ['re']")
    return {
        'main.py': 'import pkg\nprint(pkg.before is pkg.core.before, pkg.mid, pkg.after, pkg.late)\n',
        'pkg/__init__.py': 'from .core import *\n',
        'pkg/core.py': core,
        'pkg/left.py': "print('left')\nre = 10\nlabel = 20\n",
        'pkg/last.py': "print('last')\n" + exports + "\nre = 30\nlabel = 40\n",
    }


def invoke(args, cwd, env, expected):
    run = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=30)
    stdout, stderr = run.stdout.decode(), run.stderr.decode()
    print(Path(args[-1]).name, run.returncode, repr(stdout), repr(stderr), flush=True)
    tail = stderr.splitlines()[-1] if stderr else ''
    actual = (run.returncode, stdout, tail)
    if actual != expected or (not tail and stderr) or 'Unhandled exception' in stderr:
        raise ValueError(('进程结果不符', actual, expected))
    return actual


def oracle(temp):
    if sys.version_info[:3] not in {(3, 12, 13), (3, 9, 25)} or sys.implementation.name != 'cpython':
        raise ValueError('只接受已固定的 CPython')
    print(sys.version)
    results = {}
    for name in SCENARIOS:
        directory = temp / ('ordered-oracle-' + name)
        files = sources(name)
        if name == 'ordinary':
            directory.mkdir()
            (directory / 'pkg').mkdir()
            for path, code in files.items():
                (directory / path).write_bytes(code.encode())
        if directory.resolve() != directory or {str(p.relative_to(directory)) for p in directory.rglob('*')} != set(files) | {'pkg'}:
            raise ValueError(('源集合不匹配', name))
        for path, code in files.items():
            file = directory / path
            if file.resolve() != file or file.read_bytes() != code.encode():
                raise ValueError(('CP 与发射输入不同', name, path))
            print(name, path, sha256(code.encode()).hexdigest())
        results[name] = invoke([sys.executable, '-EBS', 'main.py'], directory, {'LC_ALL': 'C.UTF-8'}, RESULTS[name])
        shutil.rmtree(directory)
        if directory.exists():
            raise ValueError('对照源码未清除')
    return results


def inventory(images):
    expected = {name + suffix for name in SCENARIOS for suffix in ('.dll', '.runtimeconfig.json')}
    if images.resolve() != images or {p.name for p in images.iterdir()} != expected:
        raise ValueError('试验产物集合不对')
    return {name: sha256((images / name).read_bytes()).hexdigest() for name in sorted(expected)}


def execute():
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    images = temp / 'ordered-pe-images'
    if Path(os.environ['ORDERED_PE_OUTPUT']) != images or sys.version_info[:3] != (3, 12, 13):
        raise ValueError('非固定环境')
    before = inventory(images)
    print('搬迁前', before)
    expected = oracle(temp)
    moved = temp / '移动 有序 PE'
    if moved.exists():
        raise ValueError('已存在搬迁目录')
    images.rename(moved)
    if inventory(moved) != before:
        raise ValueError('搬迁改变了程序集')
    folder = temp / 'ordered-pe-build' / 'bin' / 'RyuPy.Runtime.Tests'
    runtime, = folder.rglob('RyuPy.Runtime.dll')
    for dep in ['RyuPy.Runtime.dll', 'Microsoft.Data.Sqlite.dll', 'SQLitePCLRaw.batteries_v2.dll',
                'SQLitePCLRaw.core.dll', 'SQLitePCLRaw.provider.e_sqlite3.dll']:
        source = runtime.with_name(dep)
        print(dep, sha256(source.read_bytes()).hexdigest())
        shutil.copyfile(source, moved / dep)
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    for trial in range(2):
        for name in SCENARIOS:
            cwd = temp / f'ordered-empty-{trial}-{name}'
            cwd.mkdir()
            env = {
                'PATH': '', 'HOME': str(cwd), 'LC_ALL': 'C.UTF-8', 'DOTNET_ROOT': str(dotnet.parent),
                'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'DOTNET_NOLOGO': '1',
                'PYTHONPATH': '/invalid', 'PYTHONHOME': '/invalid',
            }
            # 前四项是真差分。动态属性明确拒绝，不把它称为 CP 兼容。
            want = (1, HEAD, REFUSAL) if name == 'hook' else expected[name]
            invoke([str(dotnet), str(moved / (name + '.dll'))], cwd, env, want)
    after = {k: sha256((moved / k).read_bytes()).hexdigest() for k in before}
    if after != before:
        raise ValueError('执行期间字节改变')
    print('成功：每轮 3 项正常 + 1 项精确缺项异常 + 1 项动态属性拒绝；不是 NativeAOT 或完整项目通过。')


if __name__ == '__main__':
    if sys.argv[1:] == ['execute']:
        execute()
    else:
        _, mode, path = sys.argv
        checks(mode, Path(path).read_text(encoding='utf-8-sig'))

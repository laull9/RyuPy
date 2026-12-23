"""仅在已审计的私有 PE 工作树中替换单测输入与期望。验证器、试验签发和运行时不改。"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import os
import runpy
import shutil
import subprocess
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
PE = HERE.parent / 'ordered_sibling_pe'
DRIVER = Path('crates/ryupy-driver/src/ordered_pe_checks.rs')
CLR = Path('runtime/RyuPy.Runtime.Tests/PyOrderedPeTests.cs')
RUST = DRIVER.with_name('ordered_root.rs')
APPEND = b'\nmod root_cases { include!("ordered_root.rs"); }\n'
TEST = 'ordered_sibling_tests::pe::root_cases::issue_source_bound_root_cases'
MANAGED = 'OrderedDualRootImagesAndMutations'
BEFORE = {
    DRIVER: '014ff9bca73918a840b920c8e1148ffebe8fab524a650d2e4bc95d426a3136d0',
    CLR: 'deba264bf8380befbb93688822dc056370dea29676fbf5907305dda37ea9aef8',
}
AFTER = {
    DRIVER: '405cce1d6eae3a5f9d6fe2fe39da59b06b57b50d375a5a82878928bf87b7b130',
    CLR: '78257d92089881d084ae7f299506dbc348091d69b17cd1b4bef51b264d6f1a6a',
    RUST: 'cb42d44ed305093285c4993691fbe2035b966a97e08fd8c9e96a475ff6c22a9a',
}
CASES = runpy.run_path(str(HERE / 'cases.py'))
need, audit, exact = [CASES[k] for k in ('need', 'audit', 'exact')]
NAMES = CASES['CASES']


def sha(path):
    need(path.resolve() == path.absolute() and path.is_file() and path.stat().st_nlink == 1, path)
    return sha256(path.read_bytes()).hexdigest()


def variant(text):
    def edit(lhs, rhs):
        nonlocal text
        need(text.count(lhs) == 1, lhs)
        text = text.replace(lhs, rhs)

    # 原来是包一次、core 两次。双根按 MethodDef 枚举顺序检查包两次，再核 core 一次。
    edit('''string[] want = control ? [] : scenario == "repeat"
            ? ["pkg:core", "pkg.core:left", "pkg.core:last", "pkg.core:left"]
            : ["pkg:core", "pkg.core:left", "pkg.core:last"];''',
         '''string[] want = ["pkg:core", "pkg:last", "pkg.core:left"];''')
    edit('OrderedGeneratedImagesAndMutations', MANAGED)
    edit('"metadata.log"', '"roots.log"')
    edit('"ordinary", "positive", "repeat", "absent", "hook"', ', '.join('"' + n + '"' for n in NAMES))
    edit('if (scenario != "positive") continue;', 'if (scenario != "rootImplicit") continue;')
    # 第一、二次调用现在属于同一真实 init，必须用第三次的委托构造跨模块伪造。
    edit('image.AsSpan(edges[1].Delegate, 4)', 'image.AsSpan(edges[2].Delegate, 4)')
    edit('left 必须先于 last', '包中的 core 必须先于 last')
    return text.encode()


def checked_files(expected):
    actual = {file: sha(file) for file in expected}
    need(actual == expected, actual)


@contextmanager
def trial(api):
    api['audit']()
    checked_files(BEFORE)
    original = {p: p.read_bytes() for p in BEFORE}
    changed = {DRIVER: original[DRIVER] + APPEND, CLR: variant(original[CLR].decode()),
               RUST: api['regular'](HERE / RUST.name)}
    need({p: sha256(raw).hexdigest() for p, raw in changed.items()} == AFTER, '候选源码不符')
    with RUST.open('xb') as out:
        out.write(changed[RUST])
    try:
        for file in BEFORE:
            file.write_bytes(changed[file])
        checked_files(AFTER)
        yield
    finally:
        checked_files(AFTER)
        for file in BEFORE:
            file.write_bytes(original[file])
        RUST.unlink()
        api['audit']()


def run(cmd, log, env=None):
    with log.open('x') as output:
        proc = subprocess.run(cmd, stdout=output, stderr=subprocess.STDOUT, env=env, timeout=900)
    text = log.read_text()
    print(text, flush=True)
    proc.check_returncode()
    return text


def inspect(temp, evidence, images):
    assets = {n + ext for n in NAMES for ext in ('.dll', '.runtimeconfig.json')}
    need({p.name for p in images.iterdir()} == assets, '产物集')
    before = {k: sha(images / k) for k in sorted(assets)}
    print('搬迁前', before)
    lines = (evidence / 'roots.log').read_text().splitlines()
    need(sum(line.startswith('reject ') for line in lines) == 7, '缺少二进制负控')
    for name in NAMES:
        need(lines.count(f"{name} sha256={before[name + '.dll'].upper()}") == 1, name)
    sources = temp / 'ordered-root-source'
    for name in NAMES:
        audit(sources / name, name)
    shutil.rmtree(sources)
    moved = temp / '移动 双星号 PE'
    need(not moved.exists() and not sources.exists(), '未清除 CP 输入或已有产物')
    images.rename(moved)
    # 从刚才五例的运行目录复制，严格复用相同的运行时及依赖。
    previous = temp / '移动 有序 PE'
    for filename in ['RyuPy.Runtime.dll', 'Microsoft.Data.Sqlite.dll', 'SQLitePCLRaw.batteries_v2.dll',
                     'SQLitePCLRaw.core.dll', 'SQLitePCLRaw.provider.e_sqlite3.dll']:
        dep = previous / filename
        need((evidence / 'execute.log').read_text().splitlines().count(filename + ' ' + sha(dep)) == 1, dep)
        shutil.copyfile(dep, moved / filename)
        before[filename] = sha(dep)
    dotnet = Path(shutil.which('dotnet')).resolve(strict=True)
    for cycle in range(2):
        checked_files({moved / name: h for name, h in before.items()})
        for name in NAMES:
            cwd = temp / f'root-empty-{cycle}-{name}'
            cwd.mkdir()
            env = dict(PATH='', HOME=str(cwd), LC_ALL='C.UTF-8', DOTNET_ROOT=str(dotnet.parent),
                       DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1',
                       PYTHONPATH='/invalid', PYTHONHOME='/invalid')
            expected = CASES['DENIED'] if name == 'rootHook' else CASES['EXPECTED'][name]
            exact([str(dotnet), str(moved / (name + '.dll'))], cwd, env, expected)
    checked_files({moved / name: h for name, h in before.items()})
    print('两轮各三项覆盖、一项缺项前缀和重试、一项拒绝。非上游整包、非 CLI、非 NativeAOT。')


def main():
    need(__debug__ and sha(PE / 'overlay.py') ==
         '941f54a8ee91e87cd406448247c3fcfe787d7cc8b11e00a72007802636507574', '试验版本')
    api = runpy.run_path(str(PE / 'overlay.py'))
    api['original']['check_root']()
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    evidence = temp / 'ordered-evidence'
    inputs = temp / 'ordered-root-source'
    images = temp / 'ordered-root-images'
    inputs.mkdir()
    for label, version in [('cp', '3.12.13'), ('older', '3.9.25')]:
        cmd = [temp / label / 'bin/python', '-IBS', HERE / 'cases.py', inputs, version]
        run(cmd, evidence / ('roots-' + version + '.txt'))
    for name in NAMES:
        audit(inputs / name, name)
    with trial(api):
        args = ['cargo', 'test', '--locked', '-p', 'ryupy-driver', '--lib', '--features',
                'ordered-sibling-pe', TEST, '--', '--exact', '--format', 'pretty']
        log = run(args, evidence / 'roots-cargo.log')
        runpy.run_path(str(PE / 'run.py'))['PREV']['check_tests'](log, {TEST})
        run(['cargo', 'clippy', '--locked', '-p', 'ryupy-driver', '--lib', '--tests',
             '--features', 'ordered-sibling-pe', '--', '-D', 'warnings'], evidence / 'roots-clippy.log')
        trx = evidence / 'roots.trx'
        run(['dotnet', 'test', 'runtime/RyuPy.Runtime.Tests/RyuPy.Runtime.Tests.csproj', '-c', 'Release',
             '--artifacts-path', temp / 'ordered-pe-build', '-p:UseSharedCompilation=false',
             '--filter', 'FullyQualifiedName~' + MANAGED, '--logger', 'trx;LogFileName=' + trx.name,
             '--results-directory', evidence], evidence / 'roots-runtime.log',
            dict(os.environ, ORDERED_PE_OUTPUT=str(images)))
        result, = ET.parse(trx).findall('./{*}Results/{*}UnitTestResult')
        need(result.attrib['testName'].endswith('.' + MANAGED) and result.attrib['outcome'] == 'Passed',
             result.attrib)
    inspect(temp, evidence, images)


if __name__ == '__main__':
    main()

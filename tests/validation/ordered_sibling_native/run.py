"""已验证的有序 PE → 原版 driver 薄宿主 → 搬迁 native_aot。仅测试，不给 CLI 新准入。"""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
PINNED = {
    'ordered_sibling/check.py': 'd8cfbd398eb9d6b56de25cf765a3fdbde656e00da64d2fbe9864e6e847fe7cef',
    'ordered_sibling/ordered_sibling.rs': '308ca57ce3299a3979ffe95919ab3b3b73830e61370a53103c52fcb7ac928ec5',
    'ordered_sibling/ordered_sibling_checks.rs': 'b1b91af708222e8fa8985dc2cd48b004bab58a5f00ecf49dec532822a414bfb9',
    'ordered_sibling/ordered_sibling_tests.rs': '3259a93ad5afedbd217c928bef892f00b0c5f2b1680d9e6539b19a25b2ee581c',
    'ordered_sibling/overlay.py': 'd2a964b6296133b176801cd729f9271c1ad114a7a179807c15f53513e878d1f6',
    'ordered_sibling_pe/PyOrderedPeTests.cs': 'deba264bf8380befbb93688822dc056370dea29676fbf5907305dda37ea9aef8',
    'ordered_sibling_pe/PyOrderedSibling.cs': 'fbea8404a43ed7d2e56709f7c99efd7277e09ae3d3509ae052357997ec60f846',
    'ordered_sibling_pe/PyOrderedSiblingTests.cs': '25afb9d49842b2082240a6b01c8bdfcd5ed20c001ac32511a365c9362e8debcc',
    'ordered_sibling_pe/ordered_pe_checks.rs': '014ff9bca73918a840b920c8e1148ffebe8fab524a650d2e4bc95d426a3136d0',
    'ordered_sibling_pe/ordered_trial.rs': '6f2f6c243210ba1dc7bcc181320bf18ca9c3aeeecec05fb22b5ec35b6ada6953',
    'ordered_sibling_pe/overlay.py': '941f54a8ee91e87cd406448247c3fcfe787d7cc8b11e00a72007802636507574',
    'ordered_sibling_pe/run.py': 'ef2e847b151634763af3c3a1ca12a10afd4cdefe84cccb98181ff495ae41a347',
    'ordered_sibling_native/native.rs': 'cd0fdb634cd3bdc333ee6c3833734a0f8c2c188949f6741f1c7112ab177f6aa1',
}
TEST = Path('crates/ryupy-driver/src/ordered_sibling_tests.rs')
NEW = TEST.with_name('ordered_native.rs')
APPEND = b'\n#[cfg(feature = "ordered-sibling-pe")]\n#[path = "ordered_native.rs"]\nmod native;\n'
AFTER = '2af6846ab9b6f04676e9d9b72e6c911695b20df65f3afefe7ce73301a0ce2e0b'
CASE = 'ordered_sibling_tests::native::publish_verified_pe_images'
JIT = '移动 有序 PE'
INPUT = 'ordered-native-input'
BUILD = 'ordered-pe-build'
HOST = 'internal static class Program { private static int Main(string[] args) => global::RyuPy.Generated.Module.Main(args); }\n'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def plain(path):
    need(path.is_file() and path.resolve() == path.absolute(), ('非普通文件', path))
    return path.read_bytes()


def sha(path):
    return sha256(plain(path)).hexdigest()


def pin():
    for key, digest in PINNED.items():
        need(sha(HERE.parent / key) == digest, ('前置版本漂移', key))
    print('核验图、PE、执行对照与原生测试源码', len(PINNED))


@contextmanager
def activation(pe):
    # 只给临时测试模块追加一个受特性保护的单测。原有导入、降低、ABI、运行时字节不变。
    pe['audit']()
    base = plain(TEST)
    trial = base + APPEND
    probe = plain(HERE / 'native.rs')
    need(not NEW.exists() and not NEW.is_symlink(), '试验路径已占用')
    need(sha256(trial).hexdigest() == AFTER, '驱动测试入口不匹配')
    need(sha256(probe).hexdigest() == PINNED['ordered_sibling_native/native.rs'], '启动器不匹配')
    with NEW.open('xb') as file:
        file.write(probe)
    try:
        TEST.write_bytes(trial)
        need(sha(TEST) == AFTER, '试验入口写入不完整')
        yield
    finally:
        need(plain(TEST) == trial and plain(NEW) == probe, '期间测试源码被改写，停止覆盖')
        TEST.write_bytes(base)
        NEW.unlink()
        pe['audit']()


def wanted(api, name):
    if name == 'hook':
        return 1, api['HEAD'], api['REFUSAL']
    return api['RESULTS'][name]


def jit_proof(temp, evidence, api):
    # 不从文件名反推：交叉检查同一运行前的清单、MethodDef 审计、JIT 后实际字节和结果。
    log = plain(evidence / 'execute.log').decode().splitlines()
    metadata = plain(evidence / 'metadata.log').decode().splitlines()
    before = plain(evidence / 'images.txt').decode().splitlines()
    cases = api['SCENARIOS']
    need(len(before) == len(cases) * 2, '输入清单数')
    need(sum(s.startswith('reject ') for s in metadata) == 7, '缺元数据负例')
    runtime = temp / JIT / 'RyuPy.Runtime.dll'
    need(log.count(f'RyuPy.Runtime.dll {sha(runtime)}') == 1, 'JIT 运行库已变')
    expected = []
    for name in cases:
        filename = name + '.dll'
        digest = sha(temp / JIT / filename)
        need(metadata.count(f'{name} sha256={digest.upper()}') == 1, ('未审计', name))
        for leaf in (filename, name + '.runtimeconfig.json'):
            receipt = f"{sha(temp / JIT / leaf)}  {temp / 'ordered-pe-images' / leaf}"
            need(before.count(receipt) == 1, ('搬迁前后字节不符', leaf))
        code, out, err = wanted(api, name)
        error = err + '\n' if err else ''
        expected.append(f'{filename} {code} {out!r} {error!r}')
        need(not (temp / ('ordered-oracle-' + name)).exists(), '对照源码未清除')
    reported = [s for s in log if s.startswith(tuple(n + '.dll ' for n in cases))]
    need(reported == expected * 2, '缺少两轮精确 JIT 对照')


def materialize(temp, api):
    root = temp / INPUT
    root.mkdir()
    runtime, = (temp / BUILD / 'bin' / 'RyuPy.Runtime.Tests').rglob('RyuPy.Runtime.dll')
    need(sha(runtime) == sha(temp / JIT / runtime.name), '测试与执行运行时不同')
    items = [runtime]
    for part in ('RuntimeDependencies.props', 'ThirdPartyNotices.sqlite3.txt'):
        file = runtime.with_name(part)
        need(sha(file) == sha(Path('runtime/RyuPy.Runtime') / part), ('依赖表或声明变化', part))
        items.append(file)
    receipts = {}
    for name in api['SCENARIOS']:
        dest = root / name
        dest.mkdir()
        for file in [*items, temp / JIT / (name + '.dll')]:
            copy = dest / file.name
            receipts[copy] = sha(file)
            shutil.copyfile(file, copy)
            need(sha(copy) == receipts[copy], ('复制变化', name, file.name))
    return receipts


def publish(pe, api, evidence):
    with activation(pe):
        for label, args in (
            ('native-clippy', ['clippy', '--locked', '-p', 'ryupy-driver', '--lib', '--tests',
                               '--features', 'ordered-sibling-pe', '--', '-D', 'warnings']),
            ('native-cargo', ['test', '--locked', '-p', 'ryupy-driver', '--lib', '--features', 'ordered-sibling-pe',
                              CASE, '--', '--exact', '--test-threads=1', '--format', 'pretty']),
        ):
            result = subprocess.run(['cargo', *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            (evidence / (label + '.log')).write_bytes(result.stdout)
            print(result.stdout.decode(), flush=True)
            result.check_returncode()
        api['PREV']['check_tests'](result.stdout.decode(), {CASE})


def read_project(root, name, evidence):
    attempt, = root.glob('ryupy-aot-*')
    host = attempt / 'host'
    entry = plain(root / 'entry.txt').decode()
    need(re.fullmatch(r'RyuPyAotHost_[0-9]+_[0-9]+_[0-9]+', entry), ('入口名', entry))
    need(plain(host / 'Program.cs').decode() == HOST, '非原始直接入口')
    project = ET.fromstring(plain(host / 'Host.csproj'))
    flags = {'PublishAot': 'true', 'AssemblyName': entry, 'TargetFramework': 'net10.0',
             'TreatWarningsAsErrors': 'true', 'IlcTreatWarningsAsErrors': 'true', 'ILLinkTreatWarningsAsErrors': 'true'}
    for key, expected in flags.items():
        need(project.findtext('PropertyGroup/' + key) == expected, ('宿主参数', key))
    refs = [(ref.get('Include'), ref.findtext('HintPath')) for ref in project.findall('ItemGroup/Reference')]
    need(refs == [(n, str(root / (n + '.dll'))) for n in (name, 'RyuPy.Runtime')], ('引用错误', refs))
    need([n.get('Project') for n in project.findall('Import')] == [str(root / 'RuntimeDependencies.props')],
         '未导入原版依赖表')
    for stream in ('stdout', 'stderr'):
        path = 'publish.' + stream + '.log'
        data = plain(attempt / path)
        (evidence / (name + '.' + path)).write_bytes(data)
        if stream == 'stdout':
            need(b'Generating native code' in data, ('没有 ILC 生成记录', name))
    return attempt / 'publish', entry


def payload(root, entry):
    need({x.name for x in root.iterdir()} == {entry, 'internal'}, '入口布局不符')
    marker = json.loads(plain(root / 'internal' / '.ryupy-layout.json'))
    need(marker == {'schema_version': 1, 'kind': 'ryupy-application-layout', 'payload_mode': 'canonical-v1',
                    'entry': entry, 'entry_kind': 'native_aot'}, ('未按原版布局发布', marker))
    files = {}
    for file in sorted(root.rglob('*')):
        key = str(file.relative_to(root))
        need(not file.is_symlink(), ('链接载荷', key))
        if file.is_dir():
            continue
        low = key.lower()
        need(not low.endswith(('.dll', '.py', '.pyc', '.runtimeconfig.json', '.deps.json'))
             and not any(s in low for s in ('coreclr', 'hostfxr', 'hostpolicy', 'python')), ('非原生载荷', key))
        files[key] = (file.stat().st_size, sha(file))
    path = root / entry
    with path.open('rb') as f:
        head = f.read(20)
    need(head.startswith(b'\x7fELF\x02\x01\x01') and head[18:20] == b'\x3e\x00'
         and int.from_bytes(head[16:18], 'little') in (2, 3) and os.access(path, os.X_OK), '非 x64 ELF 入口')
    return files


def relocate(temp, api, evidence, inputs):
    dest = temp / '原生 搬迁'
    dest.mkdir()
    products = {}
    for file, expected in inputs.items():
        need(sha(file) == expected, ('发布输入变更', file))
    for name in api['SCENARIOS']:
        source, entry = read_project(temp / INPUT / name, name, evidence)
        frozen = payload(source, entry)
        moved = dest / name
        source.rename(moved)
        need(payload(moved, entry) == frozen, ('搬迁字节不一致', name))
        result = subprocess.run(['readelf', '-dW', moved / entry], check=True, capture_output=True)
        (evidence / (name + '.dynamic.txt')).write_bytes(result.stdout)
        lower = result.stdout.lower()
        need(b'(needed)' in lower and not any(n in lower for n in (b'python', b'hostfxr', b'coreclr', b'hostpolicy')),
             ('ELF 加载依赖异常', name))
        products[name] = (entry, frozen)
    (evidence / 'native-images.json').write_text(json.dumps(products, indent=2) + '\n')
    return products


def execute(temp, api, products):
    # 仅本轮私有产物路径。没有 foo.dll、CLR、原 JIT 目录或 SDK 宿主工作根供运行时读取。
    for folder in (INPUT, JIT, BUILD):
        path = temp / folder
        need(path.resolve(strict=True) == path and path.is_dir(), ('非私有目录', path))
        shutil.rmtree(path)
        need(not path.exists(), ('未清除', path))
    for trial in range(2):
        for name, (entry, frozen) in products.items():
            cwd = temp / f'ordered-native-empty-{trial}-{name}'
            cwd.mkdir()
            moved = temp / '原生 搬迁' / name
            env = {'PATH': '', 'HOME': str(cwd), 'LC_ALL': 'C.UTF-8',
                   'PYTHONPATH': '/invalid', 'PYTHONHOME': '/invalid', 'DOTNET_ROOT': '/invalid'}
            want = wanted(api, name)
            process = subprocess.run([moved / entry], cwd=cwd, env=env, capture_output=True, timeout=30)
            print(trial, name, frozen[entry], process.returncode, process.stdout, process.stderr, flush=True)
            code, out, err = want
            need((process.returncode, process.stdout, process.stderr) ==
                 (code, out.encode(), (err + '\n').encode() if err else b''), ('原生输出不符', trial, name))
            need(payload(moved, entry) == frozen, ('运行后字节变化', name))
    print('NativeAOT 同批 PE 两轮：每轮 3 个正常、1 个缺项异常、1 个明确拒绝。非 CLI/OneFile 或完整项目。')


def main():
    pin()
    if sys.argv[1:] == ['pin']:
        return
    need(sys.argv[1:] == ['run'], '仅允许 pin 或 run')
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    evidence = temp / 'ordered-evidence'
    need(Path(os.environ['E']) == evidence and evidence.resolve(strict=True) == evidence, '回执目录不符')
    pe = runpy.run_path(str(HERE.parent / 'ordered_sibling_pe' / 'overlay.py'))
    api = runpy.run_path(str(HERE.parent / 'ordered_sibling_pe' / 'run.py'))
    pe['original']['check_root']()
    pe['audit']()
    jit_proof(temp, evidence, api)
    inputs = materialize(temp, api)
    publish(pe, api, evidence)
    jit_proof(temp, evidence, api)
    products = relocate(temp, api, evidence, inputs)
    execute(temp, api, products)


if __name__ == '__main__':
    main()

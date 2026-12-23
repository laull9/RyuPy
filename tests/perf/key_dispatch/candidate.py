"""只在一次性 D 内合并键判据。A/D 各自构建 CLI、留存运行库校验值、核对用户入口协议。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'tests/perf/string_repeat'), str(ROOT / 'tests'), str(HERE)]
from repeat import git, digest, host_rid
import run_projects_onefile as gate
from edits import apply

BASE = 'd5b011fc7148ee876e70a5b53a842d67e8fc9d10'
TREES = dict(A='07ee84d00ecc24b1f3ac4d4964b326f89f084691', D='005fb4a59422f4bc24f512b62afda3cf6a8bb804')
ORACLE = '99c216faf5b9315ff8d884e153e68a52d68ae5f8c36922854c278908c535b5db'


def prepare(arm):
    assert git('rev-parse', 'HEAD^{tree}') == TREES['A'] and not git('status', '--porcelain')
    path = Path('runtime/RyuPy.Runtime/PyHash.cs')
    assert digest(path) == '05f2a4824789215c085bf468da86263dfa1fba05bdc22f973d82bf5f87c7fdba'
    if arm == 'D':
        apply(path)
        assert digest(path) == '68ccdbb1f99a589ed07b9b0f05fa80a016d51cd21c955fff773ba8a109a59622'
        git('add', '--', path)
        git('diff', '--cached', '--check')
        assert git('diff', '--cached', '--name-only') == str(path)
    assert git('write-tree') == TREES[arm] and not git('diff', '--name-only')
    return {p.name: digest(p) for p in (path, path.with_name('PyExactTupleComparison.cs'),
                                        path.with_name('PyForeignExactScalar.cs'))}


def protocol(base, arm, cli, runtime):
    # 跑同源 CP、native JIT、移除编译源码后的单文件；独立于计时四原件。
    case = base / 'protocol' / arm
    evidence = case / 'evidence'
    evidence.mkdir(parents=True)
    env = {k: os.environ[k] for k in ('HOME', 'PATH', 'DOTNET_ROOT') if k in os.environ}
    env.update(LC_ALL='C.UTF-8', NO_COLOR='1', MSBUILDDISABLENODEREUSE='1',
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1', UseSharedCompilation='false')
    with tempfile.TemporaryDirectory(dir=case) as folder:
        work = Path(folder)
        src = HERE / 'protocol.py'
        entry = work / src.name
        shutil.copyfile(src, entry)
        gate.run_process([sys.executable, '-IBS', entry], work, env, evidence / 'cp', 30, evidence)
        cp = gate.streams(evidence, 'cp')
        assert not cp[1] and sha256(cp[0]).hexdigest() == ORACLE
        gate.run_process([cli, '--native', 'run', entry], work, env, evidence / 'jit', 120, evidence)
        dlls = list((work / '__pycache__' / entry.stem).rglob('RyuPy.Runtime.dll'))
        assert dlls and all(digest(d) == runtime for d in dlls)
        assert gate.streams(evidence, 'jit') == cp and digest(entry) == digest(src)
        build, binary = gate.build(cli, entry, [], work / 'out', evidence, env)
        assert binary and digest(entry) == digest(src), build
        sha = digest(binary)
        result, streams = gate.relocate(binary, work, evidence)
        assert result['exit'] == 0 and not result['failure'] and streams == cp
    return dict(oracle=ORACLE, onefile=sha, source=digest(src))


def check_scalar(dll, work):
    # 直接引用 CLI 构建实际携带的运行库。tuple 派生 reader 无需在前端放宽继承准入。
    root = work / 'scalar'
    root.mkdir()
    shutil.copyfile(HERE / 'KeyProbe.cs', root / 'KeyProbe.cs')
    shutil.copyfile(dll, root / 'RyuPy.Runtime.dll')
    (root / 'Probe.csproj').write_text("""<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<Nullable>enable</Nullable></PropertyGroup><ItemGroup>
<Reference Include="RyuPy.Runtime"><HintPath>RyuPy.Runtime.dll</HintPath></Reference>
</ItemGroup></Project>""")
    subprocess.run(['dotnet', 'build', '-c', 'Release', '--nologo'], cwd=root, check=True)
    out = root / 'bin/Release/net10.0'
    assert digest(out / 'RyuPy.Runtime.dll') == digest(dll)
    subprocess.run(['dotnet', out / 'Probe.dll'], cwd=root, check=True)


def build(base, arm):
    assert ROOT == base / ('arm-' + arm) and git('rev-parse', 'HEAD') == BASE
    sources = prepare(arm)
    cli = base / ('cli-' + arm)
    with tempfile.TemporaryDirectory(dir=base) as t:
        target = Path(t) / 'target'
        subprocess.run(['cargo', 'build', '--locked', '--release', '-p', 'ryupy-cli',
                        '--target-dir', str(target)], check=True)
        shutil.copy2(target / 'release/ryupy', cli)
        dll, = target.glob('release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        runtime = digest(dll)
        check_scalar(dll, Path(t))
    proof = protocol(base, arm, cli, runtime)
    assert not git('diff', '--name-only') and git('write-tree') == TREES[arm]
    data = dict(tree=TREES[arm], runtime=runtime, cli=digest(cli), sources=sources, protocol=proof)
    print(arm, data, flush=True)
    (base / 'evidence' / (arm + '.json')).write_text(json.dumps(data, indent=2))


if __name__ == '__main__':
    assert __debug__ and 'RYUPY_RUNTIME_DIR' not in os.environ and host_rid() == 'linux-x64'
    assert sys.version_info[:3] == (3, 12, 13)
    assert subprocess.check_output(['dotnet', '--version'], text=True).strip() == '10.0.403'
    build(Path(os.environ['RUNNER_TEMP']).resolve(), sys.argv[1])

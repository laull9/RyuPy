"""Clean cross-host directory qualification. No timing, OneFile or full typing claim."""
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("需要启用断言")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/aot")]
from cpython.support import rid, standalone_layout
from instance_class.contract import sha
from manifest_verify import read_sdk_version, verify_manifest
from native_evidence import snapshot

DLL = "RyuPy.Runtime.dll"
SDK = "10.0.403"

STATIC = ("internal static class Program { private static int Main(string[] args) => "
          "global::RyuPy.Generated.Module.Main(args); }\n")
PROVIDER = ("libpython", "ryupy.cpython", "ryupy-cpython", "cpython-provider", "ryupy_cpython")
HOST = ("coreclr", "hostfxr", "hostpolicy", "clrjit")


def save(file, data):
    file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")



def single_reference(refs, expected):
    path, = [p for p in refs if p.name.casefold() == expected.name.casefold()]
    assert path.is_absolute() and path.resolve(strict=True) == expected.resolve(strict=True) and not expected.is_symlink()


def win_ilc_response(host, assembly, proof):
    # SDK .403 + MSVC 环境 Platform=x64：只接受当前项目/程序集的严格位置，不递归挑选。
    assert rid() == "win-x64" and os.environ["Platform"] == "x64"
    assert re.fullmatch(r"RyuPyAotHost_[0-9]+_[0-9]+_[0-9]+", assembly)
    directory = host / "obj/x64/Release/net10.0/win-x64/native"
    rsp = directory / (assembly + ".ilc.rsp")
    old = host / "obj/Release/net10.0/win-x64/native"
    stdout, stderr = (host.parent / f"publish.{stream}.log" for stream in ("stdout", "stderr"))
    rows = list(directory.glob("*.ilc.rsp"))
    counts = dict(platform="x64", relative=rsp.relative_to(host).as_posix(),
                  expected_found=rsp.is_file(), candidates=len(rows), no_platform_empty=not any(old.glob("*.ilc.rsp")),
                  native_log=b"Generating native code" in stdout.read_bytes(),
                  publish_stdout=sha(stdout), publish_stderr=sha(stderr))
    if counts["expected_found"] and not rsp.is_symlink() and rsp.resolve(strict=True).is_relative_to(host):
        counts["response_sha256"] = sha(rsp)
    save(proof / "sdk-output.json", counts)
    print("Win ILC", counts, flush=True)
    assert counts["native_log"] and counts["no_platform_empty"] and counts["expected_found"]
    assert rows == [rsp] and rows[0].name == rsp.name
    assert not rsp.is_symlink() and rsp.resolve(strict=True) == host.resolve(strict=True) / rsp.relative_to(host)
    return rsp


def inspect_aot(output, source, log, rt, proof, typed, win_only=False):
    layout = standalone_layout(log, output, source.stem, rid())
    attempt, = layout.build.glob("attempt-*")
    host, = attempt.glob("ryupy-aot-*/host")
    project, program, sdk = (host / p for p in ("Host.csproj", "Program.cs", "sdk.version"))
    pe, runtime_input = attempt / (source.stem + ".dll"), attempt / DLL
    assert runtime_input.read_bytes() == rt.read_bytes() and read_sdk_version(sdk) == SDK
    xml = ET.parse(project)
    assert xml.findtext(".//PublishAot") == "true" and program.read_text(encoding="utf-8") == STATIC
    data = verify_manifest(layout.dist, layout.native, rid(), SDK, expected_instance_modules=())
    assert [(r["module_name"], r["logical_source"]) for r in data["sources"]] == [("__main__", "entry/" + source.name)]
    if win_only:
        rsp = win_ilc_response(host, xml.findtext(".//AssemblyName"), proof)
    else:
        rsp, = host.glob("obj/Release/net10.0/" + rid() + "/native/*.ilc.rsp")
    lines = rsp.read_text(encoding="utf-8-sig").splitlines()
    refs = [Path(s[3:].strip('"')) for s in lines if s.startswith("-r:")]
    assert not any(k in p.name.lower() for p in refs for k in PROVIDER + HOST)
    main, = [host / s.strip('"') for s in lines if not s.startswith("-") and s.strip('"').endswith(".dll")]
    assert main.name == xml.findtext(".//AssemblyName") + ".dll" and main.resolve(strict=True).is_relative_to(host)
    if win_only:
        assert main.resolve(strict=True) == (rsp.parent.parent / main.name).resolve(strict=True)
    for f, role in ((pe, "compiled_managed_input"), (runtime_input, "runtime_managed_input")):
        single_reference(refs, f)
        hints = [Path(unquote(s.text)) for s in xml.findall(".//Reference/HintPath")]
        single_reference(hints, f)
        row, = [r for r in data["build_inputs"] if r["role"] == role]
        assert row["size"] == f.stat().st_size and row["sha256"] in ("", sha(f))
    published = host.parent / "publish" / (xml.findtext(".//AssemblyName") + (".exe" if win_only else ""))
    assert not published.is_symlink() and sha(published) == sha(layout.native)
    plan, = layout.build.rglob("minimal.source-plan.json")
    modules = json.loads(plan.read_bytes())["modules"]
    assert modules["__main__"]["provider"]=="user_source"
    assert Path(modules["__main__"]["source"]).resolve(strict=True)==source
    assert set(modules)==({"__main__", "typing"} if typed else {"__main__"})
    if typed:
        assert modules["typing"]["provider"]=="csharp_runtime"
    for f in (plan,project,program,sdk,rsp,layout.data/"ryupy-artifact.json"):
        shutil.copyfile(f,proof/f.name)
    roles = dict(published=published,compiled_pe=pe, runtime=runtime_input, host=main, project=project, program=program,
                 ilc=rsp, sdk=sdk, manifest=layout.data / "ryupy-artifact.json", entry=layout.native)
    inputs = {name: dict(bytes=f.stat().st_size, sha256=sha(f)) for name, f in roles.items()}
    save(proof / "aot.json", dict(rid=rid(), sdk=SDK, static_entry=True, exact_references=True, files=inputs))
    print(proof.name, "ILC", sha(rsp), "Runtime", sha(rt), "PE", sha(pe), "native", sha(layout.native), flush=True)
    return layout.dist, layout.native.name


def verify_package(files, aot):
    for file in files:
        name = Path(file).name.casefold()
        assert not any(k in name for k in PROVIDER + HOST)
        assert not name.endswith((".py", ".pyc", ".zip", ".pyz", ".pyd"))
        if aot and name.endswith(".dll"):
            assert rid() == "win-x64" and file == "internal/e_sqlite3.dll"



def fixtures(typed):
    blob = git('show', GUARD+':tests/validation/legacy_clean_guard/cases.json')
    assert digest(blob)=='186f5e112b0f33f7b0145b184a7d56c77a28aacd418bc1ab6a27d3681a661175'
    data = json.loads(blob)
    keys = ['generic','io'] if typed else ['normal','wrapper','supzero','supins','rebind','aliasstate']
    def source(k):
        code = data[k]['text']
        # Disjoint class names in combined source. No printed name or logic changes.
        if k in ('supzero','supins','io'):
            code = re.sub(r'\b(Parent|Child|Alias|Box)\b',lambda m:k+m.group(),code)
        return code
    return '\n\n'.join(source(k) for k in keys),''.join(data[k]['cp'] for k in keys).encode()



GUARD = '659034a0fdb336ac48a39e5ba50b6002ff18c4d0'
STOCK = '0d4f1318def0d1957ccb9b645fe4b13328dd5eef'
TOOLS = ('runtime/RyuPy.Runtime/PyBaseObjectMethods.cs', 'runtime/RyuPy.Runtime/PyHash.cs',
         'runtime/RyuPy.Runtime/PyOrdinaryClassFinalize.cs')


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', *args], cwd=cwd)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def call(folder, label, cmd, cwd, env, timeout):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout)
    for ext,value in [('stdout',p.stdout), ('stderr',p.stderr)]:
        (folder/(label+'.'+ext)).write_bytes(value)
    save(folder/(label+'.json'), dict(exit=p.returncode,stdout=digest(p.stdout),stderr=digest(p.stderr)))
    assert not p.returncode, (label,p.returncode,p.stderr[-500:])
    return p


def dependencies(moved, exe, folder):
    # Check every shipped binary, not just the .exe. Static import evidence is
    # not a trace of every dynamic load. Classify direct and delay imports.
    records = {}
    for file in moved.rglob('*'):
        if not file.is_file():
            continue
        if os.name=='nt':
            if file.suffix.lower() not in ('.exe','.dll'):
                continue
            cmd = ['dumpbin','/nologo','/dependents',file]
        else:
            if file!=exe and file.suffix.lower()!='.dylib':
                continue
            cmd = ['otool','-L',file]
        result = subprocess.run(cmd, capture_output=True, check=True, timeout=60)
        text = result.stdout.decode('utf-8','replace')
        deps = [s.strip() for s in text.splitlines() if s.strip().lower().endswith('.dll')] if os.name=='nt' else [
            s.strip().split(' (compatibility')[0] for s in text.splitlines()[1:] if s.startswith('\t')]
        assert deps,(file,text[:200])
        assert not any(token in dep.casefold() for dep in deps for token in (*PROVIDER,*HOST,'python','hostpolicy'))
        records[file.relative_to(moved).as_posix()] = dict(sha256=sha(file),imports=deps)
    assert exe.name in records
    save(folder/'dependencies.json',records)


def qualify(work, folder, cli, rt, typed, tag):
    source, expected = fixtures(typed)
    raw = source.encode()
    assert digest(raw)==('50f377bcb0ec3b4657fda7e15662ed02d1dd8140e72a0b6e8aec9ebe0fae29d8' if typed else
                         '6beb0d682a2789e013b2725dd26fd04c38f233966ad13bc8bfff22caf10e52ec')
    assert digest(expected)==('eba71aa9a0dff77300a9f9b80833d0bb7d26b024703eca39619a974d51a9783c' if typed else
                              '483c6acd3ad739e29bd91ca1880870219c9df11307c299a44ccf19161d580502')
    cp = expected.replace(b'\n',os.linesep.encode())
    target = (b'identity True True True True True\nunbound True True\n'*2).replace(b'\n',os.linesep.encode()) if typed else cp
    folder.mkdir()
    work.mkdir()
    temp = work/'s'
    temp.mkdir()
    src = temp/'minimal.py'
    src.write_bytes(raw)
    oracle = call(folder,'cp',[sys.executable,'-IBS','-X','utf8',src],temp,os.environ,60)
    assert oracle.stdout==cp and not oracle.stderr
    out = temp/'o'
    p = call(folder,'build',[cli,'--native','build',src,'--aot','-o',out],temp,os.environ,900)
    assert src.read_bytes()==raw
    dist, entry = inspect_aot(out,src,p.stderr,rt,folder,typed,win_only=os.name=='nt')
    assert entry==('minimal.exe' if os.name=='nt' else 'minimal')
    files = snapshot(dist)[0]
    verify_package(files,True)
    assert not any('python' in f.lower() for f in files)
    moved = dist.rename(work/('移 动 '+tag))
    shutil.rmtree(temp)
    assert not temp.exists() and snapshot(moved)[0]==files
    exe=moved/entry
    dependencies(moved,exe,folder)
    wd=work/'wd'
    wd.mkdir()
    env = {k: os.environ[k] for k in ('SystemRoot','WINDIR','TEMP','TMP','TMPDIR') if k in os.environ}
    missing = str(wd/'missing')
    env.update(PATH='',HOME=str(wd),PYTHONHOME=missing,PYTHONPATH=missing,DOTNET_ROOT=missing,LC_ALL='C.UTF-8')
    p = call(folder,'clean',[exe],wd,env,90)
    assert p.stdout==target and not p.stderr and (p.stdout==cp)==(not typed)
    assert snapshot(moved)[0]==files and not temp.exists()
    save(folder/'verified.json',dict(removed=True,files=files,exe=str(exe),runtime=sha(rt),source=digest(raw),
                                    cp_exact=not typed,typed=typed,promotion=False))
    return p.stdout


def main(want):
    assert rid()==want and want in ('osx-arm64','win-x64')
    assert sys.implementation.name=='cpython' and sys.version_info[:3]==(3,12,13)
    assert not any(k.startswith('RYUPY_') for k in os.environ)
    assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
    assert git('rev-parse','HEAD^').decode().strip()==GUARD
    assert git('rev-parse',GUARD+'^{tree}').decode().strip()=='9a46977128737011fb3141991809c6674bbf056d'
    assert git('rev-parse',GUARD+'^^^').decode().strip()==STOCK
    assert git('diff','--name-status',GUARD,'HEAD').decode().splitlines()==[
        'A\t.github/workflows/legacy-guard-hosts.yml','A\ttools/legacy_guard/hosts.py']
    assert [git('rev-parse',GUARD+':'+p).decode().strip() for p in TOOLS]==[
        'de57dcbd1e7bca39c4cc37b685851d9c05647907','7d0c265e461c4cfe6c08eaaf028304a4b7cf4784',
        '971f782b5d7b3ddd006a3bb928bbf3350ae38cf5']
    temp = Path(os.environ['RUNNER_TEMP']).resolve()
    proof = temp/'evidence'
    proof.mkdir()
    subprocess.run(['dotnet','new','globaljson','--sdk-version',SDK,'--roll-forward','disable','-o',temp],check=True)
    tools = {}
    observations = {}
    failures = []
    for arm,rev in [('stock',STOCK),('guard',GUARD)]:
        tree = temp/('s0' if arm=='stock' else 'g0')
        git('worktree','add','--detach',str(tree),rev)
        assert git('rev-parse','HEAD',cwd=tree).decode().strip()==rev
        assert not git('status','--porcelain','--untracked-files=all',cwd=tree)
        assert subprocess.check_output(['dotnet','--version'],cwd=tree).decode().strip()==SDK
        target=temp/('t0' if arm=='stock' else 't1')
        env=dict(os.environ,CARGO_TARGET_DIR=str(target))
        subprocess.run(['cargo','build','--locked','-q','-p','ryupy-cli'],env=env,cwd=tree,check=True,timeout=1200)
        cli = target/'debug'/('ryupy.exe' if os.name=='nt' else 'ryupy')
        rt, = cli.parent.glob('build/*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll')
        tools[arm]=dict(cli=sha(cli),runtime=sha(rt),head=rev,python=sha(sys.executable),rid=want,
                        source=[sha(tree/p) for p in TOOLS],trees=git('rev-parse','HEAD:runtime','HEAD:crates',cwd=tree).decode().splitlines())
        save(proof/'tools.json',tools)
        for typed in ([True] if arm=='stock' else [False,True]):
            tag=arm+('-typed' if typed else '-ordinary')
            try:
                observations[tag]=qualify(temp/tag,proof/tag,cli,rt,typed,tag)
            except Exception as exc:
                import traceback
                traceback.print_exc()
                failures.append((tag,repr(exc)))
        assert not git('status','--porcelain','--untracked-files=all',cwd=tree)
    assert not failures,failures
    assert tools['guard']['runtime']!=tools['stock']['runtime']
    assert observations['guard-typed']==observations['stock-typed']
    save(proof/'result.json',dict(guard=GUARD,stock=STOCK,ordinary=6,typed='stock only',promotion=False))


if __name__=='__main__':
    main(sys.argv[1])

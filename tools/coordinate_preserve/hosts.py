"""只在对应真机验证原 fixture 的 A/B JIT 和一次 B 目录 NativeAOT；不跨平台比较速度。"""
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
from cpython.support import built_product, rid, standalone_layout
from instance_class.contract import pe_timestamp_equivalence, sha
from manifest_verify import read_sdk_version, verify_manifest
from native_evidence import snapshot

DLL = "RyuPy.Runtime.dll"
SDK = "10.0.403"
INPUTS = (("tests/projects/probes/unicode_coordinates.py", 81, "dfd3a023235832361f5b6dc16ce2e86f26c82b37"),
          ("tests/fixtures/str_subclass/regex_subject.py", 18, "243e26110e549a8b9ee28fc550e9bd95486a71d7"))
STATIC = ("internal static class Program { private static int Main(string[] args) => "
          "global::RyuPy.Generated.Module.Main(args); }\n")
PROVIDER = ("libpython", "ryupy.cpython", "ryupy-cpython", "cpython-provider", "ryupy_cpython")
HOST = ("coreclr", "hostfxr", "hostpolicy", "clrjit")


def save(file, data):
    file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def tests_receipt(trx, proof, arm):
    rows = ET.parse(trx).findall(".//{*}UnitTestResult")
    tests = sorted(row.attrib["testName"] for row in rows)
    # SDK .403，冻结同一源树的两类 13 + 3 个 TRX 名字（含各参数），不能两边一起少测。
    identity = hashlib.sha256("\n".join(tests).encode()).hexdigest()
    passed = sum(row.attrib["outcome"] == "Passed" for row in rows)
    print(arm, "TRX", sha(trx), passed, "/", len(tests), identity, flush=True)
    assert passed == len(tests) == len(set(tests)) == 16
    assert identity == "7443ddfa4703ece7fd5145645b9d474225d59a51ddcef169494cddce1e6a4ea1"
    save(proof / (arm + "-tests.json"), dict(names=tests, identity=identity, passed=passed, trx_sha256=sha(trx)))
    return tests


def keep_streams(proof, tag, streams):
    for name, value in zip(("stdout", "stderr"), streams, strict=True):
        (proof / (tag + "." + name)).write_bytes(value)


def invoke(command, cwd, env, proof, tag, *, missing=False, limit=90):
    result = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=limit)
    # 失败流或构建日志中可含绝对路径；仅另存通过对照的 fixture 原字节。
    data = dict(exit=result.returncode, stdout=hashlib.sha256(result.stdout).hexdigest(),
                stderr=hashlib.sha256(result.stderr).hexdigest())
    save(proof / (tag + ".json"), data)
    print(proof.parent.name, proof.name, tag, data, flush=True)
    if missing:
        assert result.returncode and not result.stdout and b"RyuPy.Runtime" in result.stderr
    elif result.returncode:
        raise ValueError((tag, data))
    return result.stdout, result.stderr


def runtime(arm, temp, proof):
    root = temp / ("rt-" + arm)
    extra = [] if arm == "A" else ["-p:ExperimentalTextCoordinates=true"]
    env = dict(os.environ, PYTHON=sys.executable, RYUPY_COORDINATES_EXPECTED=str(arm == "B").lower())
    subprocess.run(["dotnet", "test", "runtime/RyuPy.Runtime.Tests/RyuPy.Runtime.Tests.csproj",
                    "-c", "Release", "-m:1", "--artifacts-path", root, *extra,
                    "--filter", "FullyQualifiedName~PyTextCoordinatesTests|FullyQualifiedName~PyRegexTextSubjectTests",
                    "--logger", f"trx;LogFileName={arm}.trx", "--results-directory", root],
                   env=env, check=True, timeout=540)
    names = tests_receipt(root / (arm + ".trx"), proof, arm)
    rt = root / "bin/RyuPy.Runtime/release" / DLL
    assert rt.read_bytes() == (root / "bin/RyuPy.Runtime.Tests/release" / DLL).read_bytes()
    print(arm, DLL, sha(rt), flush=True)
    return rt, names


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


def inspect_aot(output, source, log, rt, proof, win_only=False):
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
    roles = dict(compiled_pe=pe, runtime=runtime_input, host=main, project=project, program=program,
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


def jit_witness(exe, clean, cwd, proof, expected):
    # 独立复跑：host 解析证据加缺 DLL 反证，不能声称是系统逐个映射的快照。
    runtime = exe.parent / "internal" / DLL
    trace = cwd / "host.trace"
    env = dict(clean, DOTNET_HOST_TRACE="1", DOTNET_HOST_TRACEFILE=str(trace))
    assert invoke([exe], cwd, env, proof, "host") == expected
    buf = trace.read_bytes()
    log = buf.decode("utf-16" if buf.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig").casefold()
    assert str(runtime).casefold() in log and str(runtime.with_name(exe.stem + ".dll")).casefold() in log
    assert not any(token in log for token in PROVIDER)
    save(proof / "host-path.json", dict(runtime=sha(runtime), trace_sha256=sha(trace), matched=True))
    parked = runtime.rename(cwd / "removed.bin")
    try:
        invoke([exe], cwd, clean, proof, "missing", missing=True)
    finally:
        parked.rename(runtime)


def check_case(work, evidence, cli, target, entry, raw, rt, expected, aot=False, win_only=False):
    proof = evidence / target
    proof.mkdir()
    work = work / ("u" if entry == "unicode_coordinates.py" else "r")
    work.mkdir(exist_ok=True)
    folder = work / "s"
    folder.mkdir()
    source = folder / entry
    source.write_bytes(raw)
    out = folder / "o"
    env = dict(os.environ, RYUPY_RUNTIME_DIR=str(rt.parent))
    flags = ["--aot"] if aot else []
    _, log = invoke([cli, "--native", "build", source, *flags, "-o", out], folder, env, proof, "build", limit=720)
    assert source.read_bytes() == raw
    if aot:
        package, entry_name = inspect_aot(out, source, log, rt, proof, win_only)
    else:
        layout = built_product(log, out, source.stem, "jit")
        package, entry_name = layout.root, layout.entry.name
        assert (layout.data / DLL).read_bytes() == rt.read_bytes()
        pe = (layout.data / (source.stem + ".dll")).read_bytes()
    assert entry_name == source.stem + (".exe" if os.name == "nt" else "")
    files = snapshot(package)[0]
    verify_package(files, aot)
    moved = package.rename(work / ("移 动 " + target))
    shutil.rmtree(folder)
    assert not folder.exists() and files == snapshot(moved)[0]
    exe = moved / entry_name
    cwd = work / ("cwd-" + target)
    cwd.mkdir()
    clean = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP", "TMPDIR") if k in os.environ}
    missing = str(cwd / "absent")
    clean.update(PATH="", HOME=str(cwd), PYTHONHOME=missing, PYTHONPATH=missing,
                 DOTNET_ROOT=missing if aot else str(Path(shutil.which("dotnet")).resolve().parent),
                 DOTNET_NOLOGO="1", LC_ALL="C.UTF-8")
    if not aot:
        jit_witness(exe, clean, cwd, proof, expected)
    actual = invoke([exe], cwd, clean, proof, "clean")
    assert actual == expected
    keep_streams(proof, "clean", actual)
    assert files == snapshot(moved)[0]
    save(proof / "verified.json", dict(removed=True, entry=entry_name, files=files, runtime=sha(rt), mode=target))
    print(entry, target, "deployed", sha(exe), "Runtime", sha(rt), flush=True)
    return None if aot else pe


def paired(p, q):
    result = pe_timestamp_equivalence(p, q)
    # 上传两段摘要和时间戳而非真实 DLL（可能有嵌入 PDB 或绝对路径）。
    start = result["allowed_offset"]
    result["segments"] = [
        dict(prefix=hashlib.sha256(v[:start]).hexdigest(), suffix=hashlib.sha256(v[start + 4:]).hexdigest())
        for v in (p, q)]
    return result


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main(want, win_only=False):
    if win_only:
        assert want == "win-x64" and os.name == "nt" and os.environ["Platform"] == "x64"
    assert rid() == want and want in ("win-x64", "osx-arm64")
    assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13)
    assert not any(k.startswith("RYUPY_") or k.lower() == "experimentaltextcoordinates" for k in os.environ)
    assert git("rev-parse", "HEAD").decode().strip() == os.environ["GITHUB_SHA"]
    git("diff", "--exit-code", "HEAD^", "HEAD", "--", ".", ":(exclude)tools/coordinate_preserve/hosts.py",
        ":(exclude).github/workflows/coordinate-hosts.yml")
    product = git("rev-parse", "HEAD:runtime", "HEAD:crates", "HEAD:tests").decode().splitlines()
    tests_tree = ("39476eb3978689cedaca78e23dacebc2c5fbb220" if win_only else
                  "12fe6e5013c6366b5cc666aaf9b3858b7887309f")
    assert product == ["f37b63024bcf094a3f8ea7e8a9ed5fb9e46620c2", "961d376dbd363b48d5babce11793701990218f1e",
                       tests_tree]
    parent = git("rev-parse", "HEAD^").decode().strip()
    assert parent == ("d330b5dcc3bd36fb675465e1d2ae2ceaf98508ce" if win_only else
                      "ee3fa20759b3c26f1eba652116055d86cdfcbb3f")
    git("diff", "--exit-code", "HEAD")
    rust = subprocess.check_output(["rustc", "-vV"]).decode().splitlines()
    target = {"win-x64": "x86_64-pc-windows-msvc", "osx-arm64": "aarch64-apple-darwin"}[want]
    assert "host: " + target in rust and "release: 1.99.1" in rust
    temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    proof = temp / "evidence"
    proof.mkdir()
    for path in (ROOT.parent, temp):
        subprocess.run(["dotnet", "new", "globaljson", "--sdk-version", SDK,
                        "--roll-forward", "disable", "-o", path], check=True)
    assert subprocess.check_output(["dotnet", "--version"]).strip().decode() == SDK
    subprocess.run(["cargo", "build", "--locked", "-p", "ryupy-cli"], check=True, timeout=1200)
    cli = ROOT / "target/debug" / ("ryupy.exe" if os.name == "nt" else "ryupy")
    tools = dict(cli=sha(cli), python=sha(sys.executable), sdk=SDK, rid=want, head=os.environ["GITHUB_SHA"],
                 rust=rust[0], host=target, parent=parent, runtime_tree=product[0], crates_tree=product[1],
                 tests_tree=product[2])
    save(proof / "tools.json", tools)
    print("source/tools", tools, flush=True)
    if not win_only:
        a, tests = runtime("A", temp, proof)
    b, other = runtime("B", temp, proof)
    if not win_only:
        assert tests == other and a.read_bytes() != b.read_bytes()
    runtimes = [b] if win_only else [a, b]
    signed = list(map(sha, runtimes))
    inputs = []
    with tempfile.TemporaryDirectory(dir=temp, prefix="h") as tmp:
        work = Path(tmp).resolve()
        for path, count, blob in (INPUTS[:1] if win_only else INPUTS):
            # 不受检出目录自动 CRLF 转换影响；测试 stdout 始终按目标 OS 原字节逐一核对。
            assert git("rev-parse", "HEAD:" + path).decode().strip() == blob
            raw = git("cat-file", "blob", blob)
            entry = work / Path(path).name
            entry.write_bytes(raw)
            folder = proof / entry.stem
            folder.mkdir()
            expected = invoke([sys.executable, "-IBS", "-X", "utf8", entry], work, os.environ, folder, "cp")
            entry.unlink()
            out, err = expected
            assert not err and len(out.splitlines()) == count and out.count(os.linesep.encode()) == count
            assert out.count(b"\r") == (count if os.name == "nt" else 0)
            keep_streams(folder, "cp", expected)
            inputs.append((entry, raw, expected, folder))
            if win_only:
                save(folder / "input.json", dict(blob=blob, source=hashlib.sha256(raw).hexdigest(), lines=count))
                continue
            pair = [check_case(work, folder, cli, arm, entry.name, raw, rt, expected)
                    for arm, rt in (("A", a), ("B", b))]
            pe = paired(*pair)
            print(entry.name, blob, "PE A/B", pe["original_sha256"], pe["actual_sha256"], flush=True)
            save(folder / "pair.json", dict(pe=pe, blob=blob,
                                           source=hashlib.sha256(raw).hexdigest(), lines=count))
        entry, raw, expected, folder = inputs[0]
        check_case(work, folder, cli, "B-aot", entry.name, raw, b, expected, True, win_only)
    assert sha(cli) == tools["cli"] and sha(sys.executable) == tools["python"]
    assert signed == list(map(sha, runtimes))
    git("diff", "--exit-code", "HEAD")
    if win_only:
        save(proof / "complete.json", dict(host=want, jit=0, b_standalone=1, b_tests=len(other),
                                           promotion=False, runtime_B=sha(b)))
        return
    save(proof / "complete.json", dict(host=want, jit=4, b_standalone=1, tests_per_arm=len(tests),
                                       promotion=False, runtime_A=sha(a), runtime_B=sha(b)))


if __name__ == "__main__":
    assert sys.argv[2:] in ([], ["--win-aot"])
    main(sys.argv[1], bool(sys.argv[2:]))

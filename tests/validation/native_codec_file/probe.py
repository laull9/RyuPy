"""隔离的 codecs.open 预检。只消费已有冻结环境；不影响 20 项分母，不测 AOT 或速度。"""
from pathlib import Path
import hashlib
import io
import os
import select
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

if not __debug__:
    raise SystemExit("必须启用断言")

REPO = Path.cwd().resolve()
HERE = Path(__file__).resolve().parent
TEMP = Path(os.environ["RUNNER_TEMP"]).resolve()
CLI = REPO / "target/debug/ryupy"
RUNTIME = "RyuPy.Runtime.dll"
CP = (TEMP / "cp/bin/python", TEMP / "limit39/bin/python")
FIXTURE = REPO / "tests/fixtures/codecs_bom/utf8_file.py"
FLAGS = ["-e", "utf-8", "-o", "html"]
OUTPUT = "輸 出.html"
INPUT = "送 入.md"
OLD = b"x" * 60000
TINY = "# 读写 😀\n\nOne & two\n".encode()
WITNESS = ("stdin-map", b"", ["--file=" + OUTPUT], TINY)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def md_source(source):
    # 同一锁定 sdist；不执行归档脚本，不提取链接或任意路径。
    raw = (REPO / "third_party/projects/_dist/Markdown-3.5.2.tar.gz").read_bytes()
    assert sha(raw) == "e1ac7b3dc550ee80e602e71c1d168002f062e49f1b11e26a36264dafd4df2ef8"
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        items = {f.name.split("/", 1)[1]: tar.extractfile(f).read() for f in tar if f.isfile()}
    src = {k: v for k, v in items.items() if k.startswith("markdown/") and k.endswith(".py")}
    docs = {k: v for k, v in items.items() if k.startswith("docs/") and k.endswith((".md", ".txt", ".markdown"))}

    def manifest(data):
        return sha("".join(sha(v) + "  " + k + "\n" for k, v in sorted(data.items())).encode())

    assert len(src) == 33 and manifest(src) == "e528448e31f490fb74ea89e2badfd76be207127f7578a41c30e9e878cbdb81e4"
    assert len(docs) == 36 and manifest(docs) == "a47fda39b0de2776ae02ef23ba768f754ed00e9bd821ac80d39f70133ae6972a"
    assert sha(src["markdown/__main__.py"]) == "8a79c507146ac0f04dc46d7384a92d2638b86e744ab55c9861ddf4203d774dcc"
    doc = docs["docs/extensions/api.md"]
    assert sha(doc) == "fe90f345b27483943d3bde91e65f9cad778c242df31a985dcc3b33a828100c02"
    for name, data in src.items():
        path = source / name
        assert path.resolve().is_relative_to(source)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return src, doc


def capture(args, data, env, cwd):
    proc = subprocess.run(args, input=data, capture_output=True, timeout=90, env=env, cwd=cwd)
    return proc.returncode, proc.stdout, proc.stderr


def streams(row):
    status, out, err = row
    return status, len(out), sha(out), len(err), sha(err)


def runfile(cmd, env, cwd, case):
    name, source_bytes, params, stdin = case
    before(cwd, source_bytes)
    row = capture([*cmd, *FLAGS, *params], stdin, env, cwd)
    return after(cwd, row, name, source_bytes)


def before(cwd, data):
    (cwd / OUTPUT).write_bytes(OLD)
    (cwd / INPUT).write_bytes(data)


def after(cwd, row, name, data):
    emitted = (cwd / OUTPUT).read_bytes()
    print(name, streams(row), len(emitted), sha(emitted), flush=True)
    assert (cwd / INPUT).read_bytes() == data and (cwd / "ordinary").read_bytes() == b"keep"
    return row, emitted


def oracles(root, source, cases, env, cwd):
    # 先核双 CP 和独立哨兵文档，任何前置失败都不构建 Runtime。
    results = []
    for py, version in zip(CP, ("3.12.13", "3.9.25")):
        assert py.is_file()
        actual = capture([py, "-BS", "-c", "import sys;print(sys.implementation.name,sys.version.split()[0])"], b"", env, cwd)
        assert actual == (0, f"cpython {version}\n".encode(), b"")
        print("oracle", version, digest(py), flush=True)
        fixture_cwd = root / version
        fixture_cwd.mkdir()
        fixture = capture([py, "-BS", FIXTURE], b"", env, fixture_cwd)
        print("fixture", streams(fixture), flush=True)
        assert fixture[0] == 0 and not fixture[2] and fixture[1].endswith(b"codec-file.complete True\n")
        cmd = [py, "-BS", source / "markdown/__main__.py"]
        cp = dict(env, PYTHONPATH=str(source), PYTHONHASHSEED="0")
        info = capture([*cmd, "--version"], b"", cp, cwd)
        assert info[0] == 0 and info[1] + info[2]
        refs = {}
        for case in [WITNESS, *cases]:
            name = case[0]
            row, data = runfile(cmd, cp, cwd, case)
            if name in ("combined", "output-only", "unicode", "stdin-map"):
                assert row == (0, b"", b"") and data and data != OLD
                if name == "output-only":
                    assert data == refs["combined"][1]
                refs[name] = row, data
            elif name == "input-only":
                assert row == (0, refs["combined"][1], b"") and data == OLD
                refs[name] = row, data
            else:
                assert row[0] == 1 and not row[1] and row[2] and data == OLD
        results.append((info, fixture, refs))
    # 不把带临时路径的 traceback 比作字节相同。
    assert results[0] == results[1]
    return results[0]


def runtime_pair(root, dotnet):
    assert subprocess.check_output([dotnet, "--version"]).strip() == b"10.0.403"
    dirs = []
    for arm in ("A", "B"):
        out = root / arm
        # 仅 B 编译时设置。A 必须真默认；各自独立 obj、bin。
        assert "RyuPyNativeCodecFile" not in os.environ
        args = ["-p:RyuPyNativeCodecFile=true"] if arm == "B" else []
        subprocess.run([dotnet, "test", "runtime/RyuPy.Runtime.Tests", "-c", "Release",
                        "--artifacts-path", out, *args, "--filter",
                        "FullyQualifiedName~PyCodec|FullyQualifiedName~PyIO|FullyQualifiedName~PyRegexTextSubject|FullyQualifiedName~PyOptparse"],
                       timeout=420, check=True)
        path = out / "bin/RyuPy.Runtime/release"
        print("runtime", arm, digest(path / RUNTIME), flush=True)
        dirs.append(path)
    assert digest(dirs[0] / RUNTIME) != digest(dirs[1] / RUNTIME)
    return dirs


def build(entry, target, rt, env, cwd, include=None):
    args = ["-I", include] if include else []
    row = capture([CLI, "--native", "build", entry, *args, "-o", target, "--diagnostic-stages"],
                  b"", dict(env, RYUPY_RUNTIME_DIR=str(rt)), cwd)
    print("build", entry.name, streams(row), flush=True)
    if row[0]:
        print(row[2][-1000:])
        raise SystemExit(3)
    for pattern in ("cpython-provider.json", "libpython*", "RyuPy.CPython.dll"):
        assert not list(target.rglob(pattern))
    assert digest(target / "internal" / RUNTIME) == digest(rt / RUNTIME)


def identity(item):
    return item.st_dev, item.st_ino


def loader_witness(exe, app, dll, env, cwd):
    # 原始 Markdown --file 且不传输入文件；core.py 在写出前须先读完 stdin。
    # 保留管道写端，未核完前一个字节也不交付。每次仅接受同一快照中的完整三元组。
    name, data, params, stdin = WITNESS
    before(cwd, data)
    wanted = {p.name: (p, identity(p.stat()), digest(p)) for p in (exe, app, dll)}
    with subprocess.Popen([exe, *FLAGS, *params], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, cwd=cwd, env=env) as proc:
        try:
            pipe = os.fstat(proc.stdin.fileno())
            assert stat.S_ISFIFO(pipe.st_mode)
            base = Path(f"/proc/{proc.pid}")
            end = time.monotonic() + 30
            while True:
                if proc.poll() is not None:
                    out, err = proc.communicate()
                    raise AssertionError(("加载核验前已退出", streams((proc.returncode, out, err)), err[-500:]))
                seen = set()
                for line in (base / "maps").read_text().splitlines():
                    fields = line.split(None, 5)
                    if len(fields) != 6:
                        continue
                    path = Path(fields[5])
                    if path.name not in wanted or path.name in seen:
                        continue
                    actual = os.makedev(*(int(v, 16) for v in fields[3].split(":"))), int(fields[4])
                    expected, inode, expected_sha = wanted[path.name]
                    assert path == expected and actual == inode and identity(path.stat()) == inode
                    seen.add(path.name)
                if seen == wanted.keys():
                    assert identity((base / "exe").stat()) == identity(exe.stat())
                    assert identity((base / "fd/0").stat()) == identity(pipe)
                    for path, inode, expected_sha in wanted.values():
                        assert identity(path.stat()) == inode and digest(path) == expected_sha
                        print("mapped", path.name, inode, expected_sha, flush=True)
                    assert proc.poll() is None and (cwd / OUTPUT).read_bytes() == OLD
                    break
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"加载缺证：{sorted(set(wanted) - seen)}")
                # 有界等待启动；不是在进程即将退出时抢采样。
                ready, _, _ = select.select([proc.stdout, proc.stderr], [], [], min(0.1, remaining))
                if ready:
                    raise AssertionError(("未交付输入即输出或关闭管道", os.read(ready[0].fileno(), 500)))
            out, err = proc.communicate(input=stdin, timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    return after(cwd, (proc.returncode, out, err), name, data)


def verify_arms(dirs, moved, cwd, child, cases, info, refs):
    app = moved / "internal/__main__.dll"
    exe, dll = moved / "__main__", app.parent / RUNTIME

    def files():
        return {p.relative_to(moved): digest(p) for p in moved.rglob("*") if p.is_file()}

    control = files()
    for arm, rt in zip(("A", "B"), dirs):
        shutil.copyfile(rt / RUNTIME, dll)
        now = files()
        assert now.keys() == control.keys() and all(
            k == dll.relative_to(moved) or now[k] == control[k] for k in now)
        assert digest(dll) == digest(rt / RUNTIME)
        print("arm", arm, len(now), digest(app), digest(exe), digest(dll), flush=True)
        # 版本命令独立运行，不能当成运行映像见证。
        version = capture([exe, "--version"], b"", child, cwd)
        print("--version", streams(version), flush=True)
        assert version == info
        if arm == "A":
            # 默认关时，另用一个从未创建的目标；不把 B 的哨兵反例当作 A 的证据。
            target = cwd / "未创建.html"
            before_names = {p.name for p in cwd.iterdir()}
            assert not target.exists()
            off = capture([exe, *FLAGS, "--file=" + target.name], WITNESS[3], child, cwd)
            assert off[0] == 1 and not off[1]
            assert b"AttributeError: module 'codecs' has no attribute 'open'" in off[2]
            assert not target.exists() and {p.name for p in cwd.iterdir()} == before_names
            print("default-off did not create output", streams(off), flush=True)
        for case in [WITNESS, *cases]:
            name = case[0]
            if arm == "A" and name not in ("stdin-map", "combined", "output-only"):
                continue
            if name == "stdin-map":
                result = loader_witness(exe, app, dll, child, cwd)
            else:
                result = runfile([exe], child, cwd, case)
            (rc, out, err), data = result
            if rc:
                print("actual-error", err[-730:], flush=True)
            if arm == "A":
                assert rc == 1 and not out and b"codecs" in err and b"open" in err and data == OLD
            elif name == "input-only" and result != refs[name]:
                # 标准流是另一条实验线。只接受已知阻塞，并显式标为未通过。
                assert rc == 1 and not out and b"AttributeError" in err and b"buffer" in err and data == OLD
                print("not-certified: stdout.buffer", flush=True)
            elif name in refs:
                assert result == refs[name]
            else:
                kind = {"invalid-utf8": b"UnicodeDecodeError", "missing": b"FileNotFoundError",
                        "output-parent": b"NotADirectoryError"}[name]
                assert rc == 1 and not out and kind in err and data == OLD
                if name == "invalid-utf8":
                    assert b"position 5" in err
        assert now == files()


def fixtures(root, cwd, env, child, rt, baseline):
    # 原生重绑拒绝为预期边界，不是与 Python 同义。每个分支都独立重启并检查唯一哨兵。
    for unit, origin in (("utf8_file", FIXTURE), ("binding_guard", HERE / "binding_guard.py")):
        entry = root / origin.name
        shutil.copyfile(origin, entry)
        target = root / (unit + "-build")
        build(entry, target, rt, env, cwd)
        entry.unlink()
        moved = cwd / unit
        shutil.move(target, moved)
        exe = moved / unit
        dll = moved / "internal" / RUNTIME
        print("unit", unit, digest(origin), digest(exe), digest(moved / "internal" / (unit + ".dll")),
              digest(dll), flush=True)
        if unit == "utf8_file":
            trial = cwd / "fixture-runtime"
            trial.mkdir()
            actual = capture([exe], b"", child, trial)
            print("fixture", streams(actual), actual[2][-500:], flush=True)
            assert actual == baseline
        else:
            labels = ["lookup", "StreamReaderWriter", "builtins", "open", "builtins.open", "module-dict"]
            labels.extend(map(str, range(22)))
            assert len(set(labels)) == 28
            failed = []
            for i, label in enumerate(labels):
                trial = cwd / f"trial-{i}"
                trial.mkdir()
                sentinel = trial / "样 本.txt"
                sentinel.write_bytes(b"\xffmark\x00")
                expected = ("binding denied" if i < 4 else "write denied" if i == 4
                            else "no dictionary" if i == 5 else "argument denied")
                actual = capture([exe, label], b"", child, trial)
                ok = actual == (0, (expected + " " + label + "\n").encode(), b"")
                intact = list(trial.iterdir()) == [sentinel] and sentinel.read_bytes() == b"\xffmark\x00"
                print("guard", label, streams(actual), actual[1][:96], actual[2][-400:], "intact", intact, flush=True)
                if not (ok and intact):
                    failed.append(label)
            assert not failed, failed
        assert digest(dll) == digest(rt / RUNTIME)


def main():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip()
    assert head == os.environ["GITHUB_SHA"] and sys.version_info[:3] == (3, 12, 13)
    assert not subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"])
    assert os.path.samefile(CP[0], sys.executable)
    dotnet = Path(shutil.which("dotnet")).resolve()
    sdk = dotnet.parent
    cli_sha = digest(CLI)
    print("inputs", head, cli_sha, digest(dotnet), flush=True)
    with tempfile.TemporaryDirectory(prefix="native-codec-", dir=TEMP) as work:
        root = Path(work)
        source, cwd = root / "source", root / "运行 moved"
        cwd.mkdir()
        src, doc = md_source(source)
        env = dict(LC_ALL="C.UTF-8", PATH=f"{sdk}:/usr/bin:/bin", HOME=work, TMPDIR=work,
                   DOTNET_ROOT=str(sdk), DOTNET_NOLOGO="1", DOTNET_CLI_HOME=work,
                   DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="1",
                   NO_COLOR="1", COLUMNS="80", NuGetAudit="false", DOTNET_PROCESSOR_COUNT="2",
                   MSBUILDDISABLENODEREUSE="1", DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1")
        nuget = os.environ.get("NUGET_PACKAGES", str(Path.home() / ".nuget/packages"))
        env.update(NUGET_PACKAGES=nuget, RestoreSources=nuget)
        child = dict(env, PATH="", PYTHONPATH="/absent", PYTHONHOME="/missing")
        extra = "\ufeff# 标题 😀\r\n\r\n姓名：甲、乙\r中文 & English.\r\n\r\n    x = '<a>'\r\n".encode()
        (cwd / "bad.md").write_bytes(b"hello\xffbad")
        (cwd / "ordinary").write_bytes(b"keep")
        cases = [
            ("combined", doc, ["--file=" + OUTPUT, INPUT], b"decoy"),
            ("output-only", doc, ["--file", OUTPUT], doc),
            ("input-only", doc, [INPUT], b"decoy"),
            ("unicode", extra, ["--file=" + OUTPUT, INPUT], b"decoy"),
            ("missing", extra, ["--file=" + OUTPUT, "missing.md"], b""),
            ("invalid-utf8", extra, ["--file=" + OUTPUT, "bad.md"], b""),
            ("output-parent", extra, ["--file=ordinary/x.html", INPUT], b""),
        ]
        info, fixture, refs = oracles(root, source, cases, env, cwd)
        dirs = runtime_pair(root, dotnet)
        out = root / "cli"
        build(source / "markdown/__main__.py", out, dirs[1], env, cwd, source)
        assert src == {str(f.relative_to(source)): f.read_bytes() for f in source.rglob("*.py")}
        shutil.rmtree(source)
        moved = cwd / "fixed"
        shutil.move(out, moved)
        verify_arms(dirs, moved, cwd, child, cases, info, refs)
        fixtures(root, cwd, env, child, dirs[1], fixture)
        assert digest(CLI) == cli_sha


if __name__ == "__main__":
    main()

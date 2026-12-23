"""Pinned oracle + opt-in rejection checks only. Never execute a compiler product."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
SOURCES = {
    "main.py": "b6c03a3203b9079534386e2d6663e434abb56e563c78e335ae047493ada7288c",
    "subject.py": "34c13f6ad726a461f8a5f026a5eb3b884442e0c0fa746ee05c9ab2b9289cadf2",
    "keeper.py": "ec72cfe6a1ae5abc61199b7bfb6cf6b1af92628badd0ba746fb1554b86bba499",
    "retry.py": "db5346b2ed4e41a572bd1d387b118cce83bc069355e862531d9206327ca7416b",
    "pause.py": "6dec7ac033346882f86aa566b92fa0787edd58c85da33cecc6ef9840771e8bf9"
}
EXPECTED = {
    "main.py": (756, "7cb31aa599b49ee5dd9d474a6c934e4f26f099846afa5e075e77f8e8150dd0a1"),
    "retry.py": (482, "e37296b976947316f8768acf4dc66e3de5a846ab360f2bb107f57230a3bad771"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(stage, command, src, evidence, oracle):
    proc = subprocess.run(command, cwd=src, capture_output=True, timeout=8 if oracle else 120,
                          env={"LC_ALL": "C.UTF-8"} if oracle else None)
    (evidence / (stage + ".out")).write_bytes(proc.stdout)
    (evidence / (stage + ".err")).write_bytes(proc.stderr)
    (evidence / (stage + ".json")).write_text(json.dumps({
        "command": [str(arg) for arg in command],
        "executable_sha256": digest(Path(command[0]).read_bytes()),
        "returncode": proc.returncode,
        "stdout_sha256": digest(proc.stdout), "stderr_sha256": digest(proc.stderr),
    }, sort_keys=True))
    return proc


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def rejection(cli, role, mode, src, evidence):
    module = role == "module"
    filename = "probe.py" if module else "entry.py"
    target = "subject" if module else "__main__"
    stage = role + "-" + mode
    out = src.parent / stage
    command = [cli, "--native"]
    if mode == "aot":
        manifest = src / (role + ".json")
        names = ["subject", "pause", "keeper"] if module else ["pause"]
        manifest.write_text(json.dumps({
            "schema_version": 1, "modules": [{"module": x, "files": []} for x in names]
        }))
        command.extend(["build", filename, "--resources", str(manifest), "--aot"])
    else:
        command.extend([filename, "--mode", "jit"])
    command.extend(["--instance-module", target, "-o", str(out)])
    proc = run(stage, command, src, evidence, False)
    required = ["[E0100]", "subject.py" if module else filename]
    if not module and mode == "aot":
        required.append("只允许普通 ModuleFile，不能选择入口或包 `__main__`")
    else:
        required.append("实例模块首切暂不支持异步函数")
    require(proc.returncode == 1, stage + ": expected compilation refusal")
    require(all(x in proc.stderr.decode() for x in required), stage + ": wrong diagnostic")
    products = [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()
                and (p.suffix in (".dll", ".exe", ".so") or p.name in (
                    "ryupy-artifact.json", "cpython-provider.json", Path(filename).stem))]
    require(not products, stage + ": unexpected product " + repr(products))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cp", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--cli", type=Path, help="opt-in: exact native-coroutines CLI")
    args = parser.parse_args()
    cp = args.cp.resolve(strict=True)
    evidence = args.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="ryupy-frame-") as tmp:
        src = Path(tmp) / "source"
        src.mkdir()
        for name, sha in SOURCES.items():
            base = ROOT.parent / "coroutine_super" if name == "pause.py" else ROOT
            data = (base / name).read_bytes()
            require(digest(data) == sha, "fixture drift: " + name)
            (src / name).write_bytes(data)
        version = run("version", [cp, "-IBS", "-c", "import sys; print(sys.implementation.name, sys.version.split()[0])"], src, evidence, True)
        require(version.returncode == 0 and version.stdout == b"cpython 3.12.13\n" and not version.stderr, "wrong oracle")
        for name, expected in EXPECTED.items():
            proc = run("cp-" + name, [cp, "-BS", name], src, evidence, True)
            require(proc.returncode == 0 and not proc.stderr, "oracle failed: " + name)
            require((len(proc.stdout), digest(proc.stdout)) == expected, "oracle mismatch: " + name)
        print("PASS CPython 3.12.13 reference only")
        if args.cli is None:
            print("NOT RUN: native rejections, emission and execution")
            return
        # Do not let the retry script's except handlers mask the module diagnostic.
        (src / "probe.py").write_bytes(b"import subject\n")
        (src / "entry.py").write_bytes(b"from pause import Pause\nasync def task():\n    return await Pause()\n")
        for role in ("module", "entry"):
            for mode in ("jit", "aot"):
                rejection(args.cli.resolve(strict=True), role, mode, src, evidence)
        print("PASS: 4 baseline refusals only; no product was executed")


if __name__ == "__main__":
    main()

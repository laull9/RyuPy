"""One frozen native forwarding recipe. Not a dynamic compiler, provider or NetworkX gate."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
tools = runpy.run_path(str(HERE.parent / "ordinary_mi/view_gate.py"))
run, require = tools["run"], tools["require"]
PROFILE = r"""
import json,runpy,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
rows=[]
files={str(Path(n).resolve()):n for n in ('dispatch.py','sample.py')}
def trace(frame, event, arg):
    if event != 'call': return
    c=frame.f_code
    if c.co_filename == 'unit.source':
        if c.co_name != '<module>':
            rows.append(['native-template',c.co_name])
    elif c.co_filename in files:
        kind='module' if c.co_name=='<module>' else 'function'
        rows.append([kind,files[c.co_filename],c.co_qualname,0 if kind=='module' else c.co_firstlineno])
sys.setprofile(trace)
runpy.run_path(str(Path('sample.py').resolve()),run_name='__main__')
sys.setprofile(None)
Path('reference.json').write_text(json.dumps(rows))
"""


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def receipts(path, reference):
    actual = []
    for line in path.read_text().splitlines():
        row = json.loads(line)
        kind = row["kind"]
        if kind == "native-template":
            require(row == dict(kind=kind, module="dispatch", function="project", target="handler"), row)
            actual.append([kind, row["function"]])
        else:
            require(row["module"] == {"sample.py": "__main__", "dispatch.py": "dispatch"}[row["file"]], row)
            require(kind in ("module", "function") and row["statement"] >= max(1, row["first_line"]), row)
            actual.append([kind, row["file"], row["qualname"], row["first_line"]])
    require(actual == reference, ("call order/ownership", actual, reference))
    return dict(events_sha256=digest(path), counts=dict(Counter(row[0] for row in actual)))


def verify_pe(managed, root):
    decoder = HERE.parents[1] / "validation/source_provenance/ci/read_pe_decoder.py"
    raw, _ = run([sys.executable, "-IBS", decoder, managed, "new", "sample"], root)
    pe = json.loads(raw)
    require(pe["sha256"] == digest(managed), "wrong PE")
    targets = [i["target"] for method in pe["methods"] if method["body"]
               for i in method["body"]["instructions"] if "target" in i]
    calls = [target for target in targets if target["name"] == "RegisterForwardSignature"]
    require(calls == [dict(owner="RyuPy.Runtime.PyOps", name="RegisterForwardSignature",
                           signature_hex="0002011c0a")], ("missing compiler registration", calls))
    return dict(pe_sha256=pe["sha256"], runtime_sha256=digest(managed.parent / "RyuPy.Runtime.dll"))


def check_failures(root, cli, disabled):
    original = json.loads((root / "bank.json").read_text())
    source, = original["bodies"]
    refusal = {}

    def reject(tag, message, *, plan=None, entry="sample.py", binary=cli, operation="run"):
        flags = []
        if plan is not None:
            (root / "trial.json").write_text(json.dumps(plan))
            flags = ["--frozen-forward-plan", root / "trial.json"]
        proc = subprocess.run([binary, "--native", *flags, operation, root / entry],
                              cwd=root, capture_output=True, timeout=180)
        require(proc.returncode != 0 and message in proc.stderr.decode() and not proc.stdout,
                (tag, proc.returncode, proc.stdout, proc.stderr[-900:]))
        refusal[tag] = message

    reject("disabled", "--frozen-forward-plan", binary=disabled, plan=original)
    reject("unregistered-site", "E0100")
    reject("no-feature", "E0100", binary=disabled)
    reject("unknown-text", "unsupported frozen forwarding unregistered source",
           plan=original, entry="unlisted.py")
    reject("reversed-static", "function code reflection is not supported", entry="bad.py")
    reject("closure", "function code reflection is not supported", entry="closed.py")
    for tag, src in {
        "wrong-order": source.replace("handler(user, path", "handler(path, user"),
        "rebound-callee": source.replace("handler(", "user("),
        "operation": source.replace("handler(user,", "handler(user + 1,"),
        "second-statement": source + "print('never')\n",
        "default": source.replace("*, mode,", "*, mode=None,"),
        "annotation": source.replace("project(user,", "project(user: int,"),
        "keyword": source.replace("mode=mode", "mode=extra"),
        "unrelated-code": "import os\n",
    }.items():
        reject(tag, "unsupported frozen-forward projection", plan=dict(original, bodies=[src]))
    reject("hash", "owner digest mismatch", plan=dict(original, source_sha256="0" * 64))
    reject("sites", "unsupported frozen-forward source sites", plan=dict(original, exec_offset=0))
    owner = root / "dispatch.py"
    raw = owner.read_bytes()
    for name in ("compile", "exec"):
        prefix = (name + " = print\n").encode()
        owner.write_bytes(prefix + raw)
        plan = dict(original, source_sha256=digest(owner))
        for key in ("compile_offset", "exec_offset", "merge_offset"):
            plan[key] += len(prefix)
        reject("shadow-" + name, "requires exact unshadowed compile/exec sites", plan=plan)
        owner.write_bytes(raw)
    require(run([cli, "--native", "run", root / "cross.py"], root) ==
            (b"unsupported static forwarding replacement source ('kept',)\n", b""),
            "cross-unit code write or non-atomic failure")
    for name in ("direct", "errors", "stale", "control"):
        path = root / (name + ".py")
        expected = run([sys.executable, "-BS", path], root)
        extra = ["--frozen-forward-plan", root / "bank.json"] if name == "direct" else []
        require(run([cli, "--native", *extra, "run", path], root) == expected, name)
    return refusal


def main(args):
    require(sys.implementation.name == "cpython" and sys.version_info[:3] == (3, 12, 13), sys.version)
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / "source"
        root.mkdir()
        for path in HERE.glob("*.py"):
            if path.name != "gate.py":
                shutil.copyfile(path, root / path.name)
        bank = root / "bank.json"
        shutil.copyfile(HERE / "bank.json", bank)
        require(digest(root / "dispatch.py") == json.loads(bank.read_text())["source_sha256"], "owner drift")
        expected = run([sys.executable, "-IBS", "-c", PROFILE], root)
        require(not expected[1] and sha256(expected[0]).hexdigest() ==
                "30c31a7a24408e3fbdec503df484e1bfbfc48e26f13748adb11584b0a70d4edd", "oracle drift")
        reference = json.loads((root / "reference.json").read_text())
        require(Counter(row[0] for row in reference) == {"module": 2, "function": 12, "native-template": 7},
                reference)
        evidence = dict(mode=args.mode, owner_sha256=digest(root / "dispatch.py"), plan_sha256=digest(bank))
        if args.mode == "cp":
            tools["save_evidence"](args.evidence, "sample", expected, reference, evidence, None, None, None)
            return
        require(args.cli and args.cli.is_absolute(), "explicit absolute CLI required")
        command = [args.cli, "--native", "--frozen-forward-plan", bank]
        evidence["cli_sha256"] = digest(args.cli)
        events = base / "sample.jsonl"
        loader = None
        entry = root / "sample.py"
        if args.mode == "jit":
            require(args.disabled and args.disabled.is_absolute(), "disabled control required")
            evidence["disabled_sha256"] = digest(args.disabled)
            evidence["refusals"] = check_failures(root, args.cli, args.disabled)
            actual = run([*command, "run", entry], root, dict(os.environ, RYUPY_TEST_CIL_ENTRIES=str(events)))
            managed = root / "__pycache__/sample/internal/sample.dll"
            evidence.update(verify_pe(managed, root))
            data = managed.read_bytes()
        else:
            sys.path.insert(0, str(HERE.parents[1]))
            from benchlib.artifact import verified_native
            build = root / "build"
            _, stderr = run([*command, "build", entry, "--onefile", "-o", build], root, timeout=3600)
            binary = verified_native(build, SimpleNamespace(name="sample"), stderr, mode="onefile")
            managed, = [Path(line.split("：", 1)[1]) for line in stderr.decode().splitlines()
                        if line.startswith("CIL 中间产物：")]
            evidence.update(verify_pe(managed, root))
            data = managed.read_bytes()
            dist = build / "sample.dist"
            require(dist.is_dir() and not any(
                p.name.lower().startswith(("libpython", "cpython-provider", "ryupy.cpython"))
                or p.suffix.lower() in (".py", ".pyc") or p.name == "bank.json"
                for p in dist.rglob("*")), "unexpected payload")
            moved, target = base / "目录 sample", base / "独立 sample"
            shutil.copytree(dist, moved)
            shutil.copy2(binary, target)
            shutil.rmtree(root)
            require(not root.exists(), "input retained")
            env = dict(HOME=temp, TMPDIR=temp, PATH="", LC_ALL="C.UTF-8",
                       PYTHONHOME="/absent", PYTHONPATH="/absent")
            exe = moved / "sample"
            second = base / "standalone.jsonl"
            require(run([exe], moved, dict(env, RYUPY_TEST_CIL_ENTRIES=str(second))) == expected, "standalone")
            standalone = dict(receipts(second, reference), binary_sha256=digest(exe))
            tools["save_evidence"](args.evidence, "standalone", expected, reference, standalone,
                                   second, None, tools["verify_clean_loader"](exe, expected, True))
            shutil.rmtree(moved)
            actual = run([target], base, dict(env, RYUPY_TEST_CIL_ENTRIES=str(events)))
            evidence["onefile_sha256"] = digest(target)
            loader = tools["verify_clean_loader"](target, expected)
        require(actual == expected, (actual, expected))
        evidence.update(receipts(events, reference))
        tools["save_evidence"](args.evidence, "sample", expected, reference, evidence, events, data, loader)
        print(json.dumps(evidence))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["cp", "jit", "onefile"], required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--disabled", type=Path)
    main(parser.parse_args())

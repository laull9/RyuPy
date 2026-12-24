"""v15 精确组合的跨域实体：普通反射根、真实类局部导入和隐式生成器、注解及失败公开。"""
import json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import run_projects_onefile as native


def call(i, name):
    return i["Op"] == "call" and name in str(i["Arg"])


def slot(ins, prefix="ldloc"):
    op = ins["Op"]
    if op.startswith(prefix + ".") and op[-1].isdigit():
        return int(op[-1])
    return ins["Arg"] if op in (prefix, prefix + ".s") else None


def audit(data):
    def find(name):
        return [(m, j) for m in data["Methods"] for j, i in enumerate(m["IL"]) if call(i, name)]

    reflected = find("PyOps::FinalizeReflectedOrdinaryClass[")
    ordinary = find("PyOps::FinalizeOrdinaryClass[")
    assert len(reflected) == len(ordinary) == 1, (reflected, ordinary)
    m, rf = reflected[0]
    m2, finish = ordinary[0]
    assert m is m2 and rf < finish
    il = m["IL"]
    reflected_owner = slot(il[rf - 1])
    owner = slot(il[finish - 1])
    assert reflected_owner is not None and owner is not None and owner != reflected_owner
    starts = [j for j, i in enumerate(il) if call(i, "PyOps::IterStart[")]
    imports = [j for j, i in enumerate(il) if call(i, "PyModules::Import[") and j > rf]
    guard = [j for j, i in enumerate(il) if call(i, "PyModuleInstances::ClassCellGuard[")]
    assert len(imports) == len(starts) == len(guard) == 1
    g = guard[0]
    assert rf < imports[0] < starts[0] < finish < g
    assert slot(il[g - 1]) == owner
    fields = [(j, i["Arg"]) for j, i in enumerate(il) if i["Op"] == "stsfld" and re.search(r"__mv\d+_Owner:", str(i["Arg"]))]
    assert len(fields) == 3 and len({arg for _, arg in fields}) == 1
    initialized, prior, pub = (j for j, _ in fields)
    assert initialized < prior < imports[0] < finish < g < pub
    assert il[initialized - 1]["Op"] == "ldnull"
    assert il[prior - 3]["Op"] == "ldstr" and il[prior - 3]["Arg"] == "old"
    assert slot(il[prior - 1]) == slot(il[prior - 2], "stloc")
    internal = [(j, i["Arg"]) for j, i in enumerate(il) if g < j < pub and i["Op"] == "stsfld" and "__class_" in str(i["Arg"]) and slot(il[j - 1]) == owner]
    assert len(internal) == 1 and all(i["Arg"] != internal[0][1] or i["Op"] != "stsfld" for i in il[:g])
    assert slot(il[pub - 1]) == owner or (il[pub - 1]["Op"] == "ldsfld" and il[pub - 1]["Arg"] == internal[0][1])
    field = fields[0][1]
    assert any(call(i,"PyErrors::LoadName[") and j>=2 and row["IL"][j-1]["Arg"]=="Owner" and row["IL"][j-2]["Op"]=="ldsfld" and row["IL"][j-2]["Arg"]==field for row in data["Methods"] for j,i in enumerate(row["IL"]))
    print("V15_ACTUAL_PHYSICAL", "reflected", il[rf]["Offset"], "reflected_owner", reflected_owner, "import", il[imports[0]]["Offset"], "iter", il[starts[0]]["Offset"], "ordinary_finish", il[finish]["Offset"], "guard", il[g]["Offset"], "internal", il[internal[0][0]]["Offset"], "public", il[pub]["Offset"], "owner", owner, flush=True)


def main():
    cli, cp39, proof, old = map(lambda p: Path(p).resolve(), sys.argv[1:5])
    assert sys.version_info[:3] == (3, 12, 13)
    assert subprocess.check_output([cp39, "-V"]).strip() == b"Python 3.9.25"
    env = {k: os.environ[k] for k in ("HOME", "PATH", "DOTNET_ROOT", "TMPDIR", "RestoreSources", "NuGetAudit", "CppCompilerAndLinker") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    tool = proof / "tool"
    tool.mkdir(parents=True)
    base = HERE.parents[1] / "validation/foreach_pe_audit"
    for f in ("PeAudit.csproj", "Program.cs"):
        shutil.copyfile(base / f, tool / f)
    subprocess.run(["dotnet", "build", tool / "PeAudit.csproj", "-c", "Release", "-o", tool / "bin"], check=True, capture_output=True)
    reader = tool / "bin/PeAudit.dll"

    def test(name):
        evidence = proof / name / "evidence"
        evidence.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(HERE / name, root, dirs_exist_ok=True)
            src = root / "main.py"
            cp = [subprocess.run([exe, "-BS", src], cwd=root, env=env, capture_output=True) for exe in (sys.executable, cp39)]
            assert cp[0].returncode == cp[1].returncode == 0 and not(cp[0].stderr or cp[1].stderr) and cp[0].stdout == cp[1].stdout, cp
            expected = (0, cp[0].stdout, b"")
            for label, proc in zip(("cp312", "cp39"), cp):
                (evidence / (label + ".stdout")).write_bytes(proc.stdout)
            def run(tag, cmd, e=env):
                row = native.run_process(cmd, root, e, evidence / tag, 120, evidence, check=False)
                out, err = native.streams(evidence, tag)
                assert row["failure"] is None, (name, tag, row)
                print("V15_CROSS", name, tag, row["exit"], repr(out), repr(err), flush=True)
                return row["exit"], out, err
            observations = [run("default", [cli, "run", src])]
            for mode in ("0", "1"):
                observations.append(run("pic" + mode, [cli, "--native", "run", src], dict(env, RYUPY_PIC=mode)))
            assert all(x == observations[0] for x in observations), observations
            if name != "same_layout":
                assert observations[0] == expected, (name, observations, expected)
            else:
                old_result=run("old_v16_same_layout",[old,"run",src])
                assert observations[0]==old_result,(name,old_result,observations)
                print("V17_SAME_LAYOUT_CURRENT_OLD_BOUNDARY",old_result,flush=True)
            build = run("pemade", [cli, "--native", "build", src, "-o", root / "PE"])
            if build[0]:
                assert name == "same_layout" and build[0] == 1 and b"[E0100]" in build[2], build
                print("V15_SAME_CLASS_LAYOUT_DIAGNOSIS_COMPILE_REFUSAL", repr(build), flush=True)
                return
            pe = root / "PE" / "internal" / "main.dll"
            assert pe.read_bytes()[:2] == b"MZ"
            pe_out = run("pe", ["dotnet", pe])
            assert pe_out == observations[0]
            data = json.loads(subprocess.check_output(["dotnet", reader, pe]))
            (evidence / "physical-pe.json").write_text(json.dumps(data, ensure_ascii=False))
            if name == "combined":
                audit(data)
            if name == "mixed_control":
                import importlib.util
                spec=importlib.util.spec_from_file_location("class_control_physical",HERE.parent/"control_class_publication/gate.py")
                control=importlib.util.module_from_spec(spec);spec.loader.exec_module(control)
                control.CLASS_NAMES["prior_identity"]="Signal"
                print("V17_MIXED_CONTROL_PHYSICAL",control.publication(data,"prior_identity",True),flush=True)
            build, exe = native.build(cli, src, [], root / "out", evidence, env)
            assert exe is not None, build
            row, streams = native.relocate(exe, root, evidence)
            assert row["failure"] is None and (row["exit"], *streams) == observations[0], (name, row, streams, observations)
            print("V15_CROSS_ACTUAL", name, "matches_CP", observations[0] == expected, "expected", repr(expected), "observed", repr(observations[0]), flush=True)

    failures = []
    for name in ("combined", "future", "failure", "same_layout", "mixed_control"):
        try:
            test(name)
        except Exception:
            traceback.print_exc()
            failures.append(name)
    print("V15_CROSS_FAILURES", failures, flush=True)
    assert not failures


if __name__ == "__main__":
    main()

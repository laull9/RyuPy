"""CPython 3.12.13 -IBS run.py <repo> <sdist> [--rust]. Only in a fresh disposable checkout."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import freeze
import coreviews_ab as ab


def rust_probe(repo, work, raw, env):
    # Standalone copy: no product flags or modified compiler pipeline. Cargo target stays local.
    scratch = work / "rust"
    scratch.mkdir()
    for filename in ("Cargo.toml","Cargo.lock","rust-toolchain.toml"):
        shutil.copyfile(repo / filename, scratch / filename)
    for d in ("crates","tests","docs","runtime","vendor","third_party"):
        shutil.copytree(repo / d, scratch / d, ignore=shutil.ignore_patterns("obj","target","__pycache__",*(["bin"] if d == "runtime" else [])))
    src = scratch / "crates/ryupy-driver/src"
    with (src / "lib.rs").open("a") as f:
        f.write("\n#[cfg(test)]\nmod mapping_layout_probe;\n")
    shutil.copyfile(HERE / "mapping_layout_probe.rs", src / "mapping_layout_probe.rs")
    (src / "mapping_views.in").write_bytes(raw)
    rows = []
    for _, _, name, parent, slots in freeze.freeze(raw):
        basis = "None" if parent < 0 else f"Some({parent})"
        keys = "None" if slots is None else "Some(&" + json.dumps(slots) + ")"
        rows.append(f'("{name}", {basis}, {keys}),')
    (src / "mapping_sites.in").write_text("&[\n" + "\n".join(rows) + "\n]\n")
    args = ["cargo","test","--locked","-p","ryupy-driver","--lib","frozen_mapping_shape_product_mir","--","--nocapture"]
    p = subprocess.run(args, cwd=scratch, env=dict(env,CARGO_TARGET_DIR=str(work/"target"),CARGO_PROFILE_TEST_DEBUG="0"),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200)
    print(p.stdout.decode("utf-8",errors="replace"))
    assert p.returncode == 0 and b"1 passed; 0 failed" in p.stdout


def run():
    arg = argparse.ArgumentParser()
    arg.add_argument("repo",type=Path)
    arg.add_argument("sdist",type=Path)
    arg.add_argument("--rust",action="store_true")
    opts = arg.parse_args()
    repo = opts.repo.resolve(strict=True)
    archive = opts.sdist.resolve(strict=True)
    assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3,12,13)
    assert hashlib.sha256((HERE/"coreviews_ab.py").read_bytes()).hexdigest() == "cddb74c812302f829e6dc4e10b467edaa37b687b73dcf1e4e2a6a631cdea2125"
    env = {k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
    subprocess.run([sys.executable, "-IBS", HERE/"coreviews_ab.py", repo, archive], env=env, check=True)
    sys.path.insert(0,str(repo/"tests"))
    import run_projects_onefile as gate
    ab.load_inputs, ab.audit_sources, ab.sha256 = gate.load_inputs, gate.audit_sources, gate.sha256
    ab.repo = repo
    with tempfile.TemporaryDirectory(prefix="mapping-layout-") as tmp:
        work = Path(tmp).resolve()
        raw, _, _ = ab.prepare(archive, work)
        runtime = work/"lab/runtime"
        targets = runtime/"RyuPy.Runtime.Tests"
        for name in ("RyuPy.Runtime","RyuPy.Runtime.Tests"):
            shutil.copytree(repo/"runtime"/name, runtime/name, ignore=shutil.ignore_patterns("bin","obj"))
        shutil.copyfile(repo/"runtime/Directory.Build.props", runtime/"Directory.Build.props")
        for name in ("MappingLayout.cs","MappingSourceTests.cs"):
            dest = targets/name
            assert not dest.exists()
            shutil.copyfile(HERE/name,dest)
        freeze.emit(raw, targets/"GeneratedLayout.cs")
        cmd = ["dotnet","test",targets,"-c","Release","-p:UseSharedCompilation=false",
               "--filter","FullyQualifiedName~MappingSourceTests","--logger","console;verbosity=normal"]
        p = subprocess.run(cmd, env=dict(env, PYTHON=sys.executable, NuGetAudit="false", DOTNET_CLI_UI_LANGUAGE="en-US"),
                           cwd=runtime, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,timeout=600)
        print(p.stdout.decode("utf-8",errors="replace"))
        assert p.returncode == 0 and b"Passed: 5" in p.stdout and b"EntireVerifiedFileStorageOnly" in p.stdout
        if opts.rust:
            rust_probe(repo,work,raw,env)
        else:
            print("No Rust probe requested; emitted layout code is from Roslyn, not the RyuPy frontend.")


if __name__ == "__main__":
    if not __debug__: raise SystemExit("assertions required")
    run()

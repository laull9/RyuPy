"""只做一次同提交托管 JIT 分配诊断；不测墙钟或更换业务入口。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
from check import SOURCE, require, sha

ARCHIVES = (
    ("tomli", "2.0.1", "de526c12914f0c550d15924c62d72abc48d6fe7364aa87328337a31007fe8a4f"),
    ("tabulate", "0.9.0", "0095b12bf5966de529c0feb1fa08671671b3368eec77d7ef7ab114be2c068b3c"),
    ("sortedcontainers", "2.4.0", "25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88"),
)
MODULES = {"__main__", "sortedcontainers", "sortedcontainers.sorteddict", "sortedcontainers.sortedlist",
           "sortedcontainers.sortedset", "tabulate", "tabulate.version", "tomli", "tomli._parser",
           "tomli._re", "tomli._types"}
CASES = [("cp", 64, "cp"), ("off2", 64, "off"), ("phase2", 64, "phase"),
         ("ops8", 8, "ops"), ("ops16", 16, "ops"), ("ops64", 64, "ops")]


def revision(ref):
    return subprocess.check_output(["git", "rev-parse", ref], cwd=REPO, text=True).strip()


def inputs(work):
    app = work / "app"
    app.mkdir()
    entry = app / "batch_report.py"
    lock = REPO / "tests/projects/lock.tsv"
    shutil.copyfile(REPO / "tests/projects/probes/batch_report.py", entry)
    require(sha(entry) == SOURCE and sha(lock) == "108a09f5f7d506e2dc4cb5157dc51b0c3e1891334ebfaa20ae0ad9800fe34f78",
            "业务输入变化")
    paths = []
    for name, version, digest in ARCHIVES:
        row, = [line.split("\t") for line in lock.read_text().splitlines() if line.startswith(name + "\t")]
        require(row[:4] == [name, version, f"{name}-{version}.tar.gz", digest]
                and row[4].startswith("https://files.pythonhosted.org/packages/"), "未锁定的归档")
        archive = work / row[2]
        with urllib.request.urlopen(row[4], timeout=30) as response, archive.open("xb") as target:
            shutil.copyfileobj(response, target)
        require(sha(archive) == digest, "sdist 字节变化")
        with tarfile.open(archive) as package:
            require(all((m.isfile() or m.isdir()) and m.name.split("/")[0] == f"{name}-{version}"
                        and ".." not in m.name.split("/") for m in package), "归档成员越界")
            package.extractall(app, filter="data")
        root = app / f"{name}-{version}"
        if (root/"src").is_dir():
            root /= "src"
        require((root/name/"__init__.py").is_file(), "源布局变化")
        paths.extend(["-I", str(root)])
    (work/"paths.txt").write_text("\n".join(paths) + "\n")
    return entry, paths


def emitted(folder, work, runtime, evidence):
    env, plan = "module-environment.json", "batch_report.source-plan.json"
    for f in (env, plan):
        shutil.copyfile(folder/f, evidence/f)
    rows = json.loads((folder/env).read_bytes())["modules"]
    require(len(rows) == len(MODULES) and {m["module"] for m in rows} == MODULES and
            all(m["compiled"] is True and m["execution"] == "LegacySingleton" for m in rows), "编译模块归属")
    refs = json.loads((folder/plan).read_bytes())["modules"]
    src = {k: v["source"] for k, v in refs.items() if v.get("provider") == "user_source"}
    require(set(src) == MODULES and all(v.get("provider") in (None, "csharp_runtime", "user_source")
                                        for v in refs.values()), "非预期来源")
    sources = {}
    for key, path in src.items():
        resolved = Path(path).resolve(strict=True)
        require(resolved.is_relative_to(work/"app") and resolved.is_file(), "源码逃逸")
        sources[key] = [str(resolved.relative_to(work/"app")), sha(resolved)]
    require(sources["__main__"] == ["batch_report.py", SOURCE], "入口变化")
    require(not any("python" in p.name.lower() for p in folder.parent.rglob("*")), "意外 Python 产物")
    images = {name: sha(folder/name) for name in ("batch_report.dll", "RyuPy.Runtime.dll")}
    require(images["RyuPy.Runtime.dll"] == sha(runtime/"RyuPy.Runtime.dll"), "Runtime 不一致")
    return images, sources


def main(work, evidence):
    require(sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython", "oracle")
    require(revision("HEAD") == os.environ["GITHUB_SHA"], "HEAD")
    entry, paths = inputs(work)
    cli = REPO / "target/debug/ryupy"
    runtime = work / "out/bin/RyuPy.Runtime/release"
    args = [str(cli), "--native", "build", str(entry), "--diagnostic-stages", *paths,
            "-o", str(work/"instrumented")]
    with (evidence/"compile.log").open("xb") as log:
        subprocess.run(args, cwd=work, check=True, timeout=180, stdout=log, stderr=subprocess.STDOUT,
                       env=dict(os.environ, RYUPY_RUNTIME_DIR=str(runtime)))
    images, sources = emitted(work/"instrumented/internal", work, runtime, evidence)
    manifest = dict(head=revision("HEAD"), tree=revision("HEAD^{tree}"), parent=revision("HEAD^"),
                    trees={p: revision("HEAD:"+p) for p in ("crates", "runtime/RyuPy.Runtime", "tools/batch_body")},
                    lock=sha(REPO/"Cargo.lock"), cli_sha256=sha(cli), python=sys.version,
                    python_sha256=sha(Path(sys.executable)), archives=ARCHIVES, argv=args, mapped=images,
                    sources=sources, provider_in_product=False, dynamic_execution="unverified")
    (evidence/"manifest.json").write_text(json.dumps(manifest, indent=2))
    for tag, n, mode in CASES:
        try:
            subprocess.run([sys.executable, "-IBS", str(TOOLS/"check.py"), tag, str(n), mode],
                           cwd=work, timeout=45, check=True)
        finally:
            if (work/tag).is_dir():
                shutil.copytree(work/tag, evidence/tag)
    shutil.copyfile(work/"vector.json", evidence/"vector.json")
    subprocess.run([sys.executable, "-IBS", str(TOOLS/"review.py"), str(evidence)], check=True)


if __name__ == "__main__":
    main(*(Path(v).resolve(strict=True) for v in sys.argv[1:]))

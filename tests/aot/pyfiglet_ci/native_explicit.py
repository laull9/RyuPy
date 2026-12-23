"""Linux x64 pyfiglet 显式模块+字体验收；不参与默认项目晋升或计数。"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent), str(TESTS)]
from application_layout import application_layout, unique_object
from benchlib.artifact import host_rid, verified_native
from guards import (ARCHIVE_SHA, ENTRY_SHA, FONT_SHA, RESOURCE_SHA, exists, extract,
                    remove_copy_font, require, sha, source_unchanged)
from manifest_files import files_under

ENTRY = TESTS / "projects/entries/pyfiglet_sample.py"
RECIPE = HERE / "pyfiglet-standard.resources.json"


def prepare(inputs):
    rows = (TESTS / "projects/lock.tsv").read_text().splitlines()
    row, = [line.split("\t") for line in rows if line.startswith("pyfiglet\t")]
    require(row[:4] == ["pyfiglet", "1.0.2", "pyfiglet-1.0.2.tar.gz", ARCHIVE_SHA]
            and row[4].startswith("https://files.pythonhosted.org/packages/"), "非锁定归档")
    require(sha(ENTRY) == ENTRY_SHA and sha(RECIPE) == RESOURCE_SHA, "入口或资源声明已变")
    archive = inputs / row[2]
    subprocess.run(["curl", "-fsSL", "--proto", "=https", "--retry", "3",
                    "-o", archive, row[4]], check=True, timeout=180)
    source = inputs / "source"
    records = extract(archive, source)
    root = source / "pyfiglet-1.0.2"
    font = root / "pyfiglet/fonts/standard.flf"
    require(sha(font) == FONT_SHA and not exists(font.with_suffix(".tlf")), "原字体异常")
    shutil.copyfile(ENTRY, inputs / ENTRY.name)
    shutil.copyfile(RECIPE, inputs / RECIPE.name)
    return root, records, font.read_bytes()


def audit(dist, mode, font):
    files = files_under(dist)
    for path in files.values():
        require(path.stat().st_nlink == 1 and path.suffix not in (".py", ".pyc", ".dll")
                and "cpython" not in path.name.lower() and "libpython" not in path.name.lower(),
                f"非独立纯原生产物：{path}")
    layout = application_layout(dist)
    if mode == "standalone":
        layout.check_public_root(dist / ENTRY.stem)
    manifest = json.loads(layout.manifest.read_bytes(), object_pairs_hook=unique_object)
    require(manifest["schema_version"] == 2 and manifest["kind"] == "ryupy-native-aot-artifact"
            and manifest["target"]["rid"] == "linux-x64", "非 Linux NativeAOT 清单")
    resource, = manifest["resources"]
    consumer, = resource["consumer_module_ids"]
    anchor, = [r for r in manifest["module_locations"] if r["module_id"] == consumer]
    prefix = "internal" if layout.canonical else "_internal"
    base = prefix + "/resources/v1/modules/pyfiglet/fonts/"
    name = base + "standard.flf"
    require(anchor["module_name"] == "pyfiglet.fonts" and anchor["kind"] == "executable_relative"
            and anchor["relative_file"] == base + "__init__.py", "字体模块位置不符")
    artifact, = [r for r in manifest["artifacts"] if r["role"] == "declared_resource"]
    # ADR-0182：不依赖清单中的普通文件哈希，直接比对锁定上游的真实字节。
    require(all(r["relative_path"] == name and r["size"] == len(font) for r in (resource, artifact))
            and [n for n in files if n.endswith((".tlf", ".flf"))] == [name]
            and files[name].read_bytes() == font, "实际字体或资源清单不符")
    print(f"{mode} staging: {name}, {len(font)} bytes, sha256={FONT_SHA}", flush=True)
    return resource


def execute(label, command, work, search):
    cwd = work / label
    cwd.mkdir()
    temp = cwd / "tmp"
    temp.mkdir()
    # 原库还会主动查找 ./standard.{flf,tlf} 和系统共享目录；不把该行为当作泄漏。
    env = dict(PATH=str(cwd), HOME=str(cwd), TMPDIR=str(temp), LC_ALL="C.UTF-8",
               PYTHONPATH=str(search))
    p = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=60)
    print(f"{label}: exit={p.returncode} stdout={p.stdout[:200]!r} stderr={p.stderr[-512:]!r}",
          flush=True)
    require(not any(temp.iterdir()), f"{label} 留下解包文件")
    return p.returncode, p.stdout, p.stderr


def run(cli, work):
    require(not work.is_relative_to(TESTS.parent), "请使用仓库外临时目录")
    shared = Path("/usr/local/share/pyfiglet")
    require(not any(exists(shared / ("standard." + ext)) for ext in ("flf", "tlf")), "共享字体污染")
    inputs = work / "inputs"
    inputs.mkdir()
    root, records, font = prepare(inputs)
    entry = inputs / ENTRY.name
    oracle = execute("cpython", [sys.executable, "-SB", entry], work, root)
    require(oracle[0] == 0 and oracle[1].strip() and not oracle[2], "CPython 对照失败")
    moved = work / "迁移 目录"
    single = work / "迁移 单文件"
    for mode, flag in (("standalone", "--aot"), ("onefile", "--onefile")):
        out = inputs / mode
        result = subprocess.run([cli, "--native", "build", entry, "-I", root,
                                 "--include-module", "pyfiglet.fonts",
                                 "--resources", inputs / RECIPE.name, flag, "-o", out],
                                cwd=inputs, stderr=subprocess.PIPE, timeout=1200)
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            result.check_returncode()
        exe = verified_native(out, SimpleNamespace(name=entry.stem), result.stderr, mode=mode)
        dist = out / (entry.stem + ".dist")
        audit(dist, mode, font)
        if mode == "standalone":
            require(exe == dist / entry.stem, "目录入口位置不匹配")
            shutil.copytree(dist, moved)
        else:
            require(list(exe.parent.iterdir()) == [exe], "单文件目录有其他依赖")
            single.mkdir()
            shutil.copy2(exe, single / entry.stem)
    source_unchanged(root.parent, records)
    shutil.rmtree(inputs)
    require(not exists(inputs), "原构建树仍存在")
    # PYTHONPATH 放入同名普通包和有效字体；删除副本字体后不能靠环境救回。
    ambient = work / "ambient"
    decoy = ambient / "pyfiglet/fonts/standard.flf"
    decoy.parent.mkdir(parents=True)
    for package in (decoy.parent, decoy.parent.parent):
        (package / "__init__.py").touch()
    decoy.write_bytes(font)
    resource = audit(moved, "standalone", font)
    negative = work / "缺失 字体"
    shutil.copytree(moved, negative)
    remove_copy_font(negative, moved, decoy, resource)
    for label, folder in (("standalone", moved), ("onefile", single)):
        require(execute(label, [folder / entry.stem], work, ambient) == oracle, label + " 输出不符")
    rc, stdout, stderr = execute("negative", [negative / entry.stem], work, ambient)
    require(rc == 1 and not stdout and stderr.rstrip().endswith(b"FontNotFound: standard"),
            "缺字体未精确拒绝或被环境回填")
    shutil.copyfile(moved / resource["relative_path"], negative / resource["relative_path"])
    require(execute("restored", [negative / entry.stem], work, ambient) == oracle, "还原字体后不一致")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    args = parser.parse_args()
    require(host_rid() == "linux-x64" and sys.implementation.name == "cpython"
            and platform.python_version() == (TESTS / "pinned-python.txt").read_text().strip(),
            "需要 Linux x64 锁定 CPython")
    with tempfile.TemporaryDirectory(prefix="ryupy-pyfiglet-") as directory:
        run(args.cli.resolve(strict=True), Path(directory).resolve())

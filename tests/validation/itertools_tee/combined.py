"""六个独立的实际输入按原字节组成项目。两次独立 AOT，校验 ILC 实参后只运行搬迁结果。"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

from probe import check, digest, original, run


ENTRY = "cursor_contract"
HERE = Path(__file__).resolve().parent
CASES = ("m3_6_itertools_tee", "m3_6_itertools_tee_protocol", "m3_6_itertools_tee_lifecycle",
         "m3_6_itertools_starmap", "m3_7_copy_string")


def prepare(folder, root):
    src = root / "input"
    src.mkdir()
    function, expected = original(folder, root)
    files = {"pairwise_exact": function}
    files.update({name: (HERE.parents[1] / "e2e/phase3" / (name + ".py")).read_bytes() for name in CASES})
    for key, raw in files.items():
        path = src / (key + ".py")
        path.write_bytes(raw)
        oracle = run([sys.executable, "-IBS", path.name], src)
        if key == "pairwise_exact":
            check(oracle == expected, "与原 NetworkX 实际运行不符")
        else:
            expected += oracle
        print(key, "源", digest(raw), "输出", len(oracle), digest(oracle), flush=True)
    # 仅生成普通入口；每个输入独立成模块，不拼接或改写其全局名。
    entry = "".join("import " + key + "\n" for key in files).encode()
    (src / (ENTRY + ".py")).write_bytes(entry)
    check(run([sys.executable, "-EBS", ENTRY + ".py"], src) == expected, "CP 组合输出不符")
    files["__main__"] = entry
    return files, expected


def verify_refs(refs, pe, runtime):
    for file in (pe, runtime):
        check([path for path in refs if path.name == file.name] == [file], file.name)
        check(file.is_file() and not file.is_symlink(), file)
    check(not any(item.name == "RyuPy.CPython.dll" for item in refs), "不应链接解释器")


def receipt(root, mode, files):
    release = root / "release"
    dist = release / (ENTRY + ".dist")
    attempt, = (release / (ENTRY + ".build")).glob("attempt-*")
    pe = attempt / (ENTRY + ".dll")
    runtime = attempt / "RyuPy.Runtime.dll"
    rsp, = attempt.glob("ryupy-aot-*/host/obj/Release/net10.0/linux-x64/native/*.ilc.rsp")
    refs = [Path(line[3:]) for line in rsp.read_text(encoding="utf-8-sig").splitlines() if line.startswith("-r:")]
    verify_refs(refs, pe, runtime)
    for bad in ([root / pe.name if item == pe else item for item in refs], refs + [pe],
                [item for item in refs if item != runtime]):
        try:
            verify_refs(bad, pe, runtime)
        except ValueError:
            continue
        raise ValueError("未拦截错误 ILC 输入")
    launcher, = attempt.glob("ryupy-aot-*/host/Program.cs")
    check("global::RyuPy.Generated.Module.Main(args)" in launcher.read_text(), "非静态入口")
    manifest, = dist.rglob("ryupy-artifact.json")
    data = json.loads(manifest.read_bytes())
    check(data["target"]["rid"] == "linux-x64" and data["kind"] == "ryupy-native-aot-artifact", "目标")
    check(data["toolchain"]["sdk_version"] == "10.0.404", data["toolchain"])
    expected = {key: ("entry/" + ENTRY if key == "__main__" else "modules/" + key) + ".py" for key in files}
    names = {item["module_name"]: item["logical_source"] for item in data["sources"]}
    check(len(data["sources"]) == len(names) and names == expected, names)
    check(sorted(row["name"] for row in data["modules"]) == sorted(files), "模块归属")
    for role, file in (("compiled_managed_input", pe), ("runtime_managed_input", runtime)):
        row, = [item for item in data["build_inputs"] if item["role"] == role]
        check(row["size"] == file.stat().st_size and row["sha256"] in ("", digest(file.read_bytes())), role)
    for path in dist.rglob("*"):
        check(not path.is_symlink() and path.suffix not in {".py", ".pyc", ".dll"}
              and not path.name.startswith(("libpython", "libryupy_cpython")), path)
    selected = release / (ENTRY + ".onefile") if mode == "onefile" else dist
    if mode == "onefile":
        check(list(selected.iterdir()) == [selected / ENTRY], "单文件不应有旁件")
    for path in (dist / ENTRY, selected / ENTRY):
        with path.open("rb") as stream:
            check(stream.read(4) == b"\x7fELF", path)
    for file in (pe, runtime, rsp, launcher, manifest, dist / ENTRY, selected / ENTRY):
        print(file.relative_to(root), file.stat().st_size, digest(file.read_bytes()), flush=True)
    return selected


def execute(cli, folder, mode):
    check(mode in ("jit", "standalone", "onefile"), mode)
    check(sys.version_info[:3] == (3, 12, 13) and sys.implementation.name == "cpython", "CPython 版本")
    with tempfile.TemporaryDirectory() as name:
        root = Path(name).resolve()
        files, expected = prepare(folder, root)
        options = ["--onefile"] if mode == "onefile" else ["--mode", mode]
        release = root / "release"
        subprocess.run([cli, ENTRY + ".py", "--native", *options, "-o", release], cwd=root / "input",
                       timeout=1800, check=True)
        for key, content in files.items():
            path = root / "input" / ((ENTRY if key == "__main__" else key) + ".py")
            check(path.read_bytes() == content, key)
        selected = release if mode == "jit" else receipt(root, mode, files)
        moved = root / "迁 移" / mode
        moved.parent.mkdir()
        selected.rename(moved)
        shutil.rmtree(root / "input")
        if release.exists():
            shutil.rmtree(release)
        scratch = root / "临 时"
        scratch.mkdir()
        if mode == "jit":
            internal = moved / "internal"
            pe = internal / (ENTRY + ".dll")
            print(mode, digest(pe.read_bytes()), digest((internal / "RyuPy.Runtime.dll").read_bytes()))
            actual = run(["dotnet", pe], scratch)
        else:
            env = dict(PATH="", PYTHONHOME="/absent", PYTHONPATH="/absent", DOTNET_ROOT="/absent",
                       TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch), LC_ALL="C.UTF-8")
            proc = subprocess.run([moved / ENTRY], cwd=scratch, env=env, timeout=120, capture_output=True)
            check(not proc.returncode and not proc.stderr, (proc.returncode, proc.stderr[:1000]))
            check(not list(scratch.iterdir()), "临时目录未清空")
            actual = proc.stdout
        check(actual == expected, (mode, len(actual), digest(actual), digest(expected)))
        print(mode, "输出", len(actual), digest(actual), flush=True)


if __name__ == "__main__":
    execute(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve(strict=True), sys.argv[3])

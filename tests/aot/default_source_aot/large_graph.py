"""真实原生单文件回归：超过旧自动位置预算，但不增加显式资源授权。"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def source(root, total):
    """活动模块 + 入口 + 固定 stdlib catalog 源码；不写入仓库。"""
    root.mkdir()
    flat = [f"u{i:03}" for i in range(total - 2)]
    for i, name in enumerate(flat):
        (root / f"{name}.py").write_text(f"value = {i}\n", encoding="utf-8")
    entry = root / "main.py"
    # colorsys 是发行 CLI 明确认证的固定 catalog 源，普通用户 find_spec
    # 或只读 entry_points 不保证会进入自动位置编排。
    entry.write_text(
        "import colorsys\n"
        + "".join(f"import {name}\n" for name in flat)
        + f"print({flat[0]}.value, {flat[-1]}.value)\n"
        + "print(colorsys.rgb_to_hsv(0.0, 0.0, 0.0))\n",
        encoding="utf-8",
    )
    return entry


def run(command, cwd, *, env=None, timeout=360):
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, timeout=timeout)


def main(cli):
    with tempfile.TemporaryDirectory(prefix="ryupy-large-graph-") as directory:
        work = Path(directory)
        entry = source(work / "sources", 282)
        output = work / "build"
        cp = run([sys.executable, "-BS", entry], work, timeout=30)
        assert (cp.returncode, cp.stdout, cp.stderr) == (0, b"0 279\n(0.0, 0.0, 0.0)\n", b""), cp
        # 独立发布超过旧预算的完整图；确认 CPU 上真实执行，而非仅接受资源清单。
        built = run([cli, "--native", "build", entry, "--onefile", "-o", output], work)
        assert built.returncode == 0, (built.stdout, built.stderr)
        dist = output / "main.dist"
        receipts = list(dist.rglob("ryupy-artifact.json"))
        assert len(receipts) == 1, receipts
        record = json.loads(receipts[0].read_bytes())
        assert record["scope"]["automatic_module_locations_complete"] is True
        assert record["default_source_plan"]["mode"] == "automatic_locations"
        expected = {"__main__", "colorsys", *(f"u{i:03}" for i in range(280))}
        assert {m["module_name"] for m in record["module_locations"]} == expected
        assert not record["default_source_plan"]["deferred_sources"]
        executable = output / "main.onefile" / "main"
        assert list(executable.parent.iterdir()) == [executable]
        moved = work / "搬迁 graph"
        moved.mkdir()
        published = moved / executable.name
        shutil.copy2(executable, published)
        shutil.rmtree(entry.parent)
        shutil.rmtree(output)
        run_env = {"PATH": "", "HOME": str(work), "TMPDIR": str(work), "LC_ALL": "C.UTF-8"}
        actual = run([published], work, env=run_env, timeout=30)
        assert (actual.returncode, actual.stdout, actual.stderr) == (cp.returncode, cp.stdout, cp.stderr), actual

        over = source(work / "over-limit", 513)
        blocked = run([cli, "--native", "build", over, "--onefile", "-o", work / "rejected"], work)
        assert blocked.returncode != 0 and any(
            message.encode() in blocked.stderr for message in
            ("默认AOT位置超过512项", "默认来源硬图超过512节点或4MiB")
        ), blocked
        assert not (work / "rejected/main.onefile/main").exists()
    print("282 个自动位置真机单文件；513 项仍拒绝。")


if __name__ == "__main__":
    if not __debug__ or sys.platform != "linux" or len(sys.argv) != 2:
        raise SystemExit("用启用断言的 Linux Python 指定本次 Release CLI")
    main(Path(sys.argv[1]).resolve(strict=True))

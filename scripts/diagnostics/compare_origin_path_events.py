"""对照编译器的冷路径预测与 CPython 实际模块执行。原始与观察进程分别执行，绝不批准外部源码。"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile


def child(entry, root_name, record):
    import runpy

    events = []
    def observe(frame, event, value):
        if event in ("call", "return") and frame.f_code.co_name == "<module>":
            name = frame.f_globals.get("__name__", "")
            if name == root_name or name.startswith(root_name + "."):
                events.append([event, name, os.path.realpath(frame.f_code.co_filename)])
    sys.path.insert(0, str(pathlib.Path(entry).parent))
    sys.argv = [entry]
    sys.setprofile(observe)
    try:
        runpy.run_path(entry, run_name="__main__")
    finally:
        sys.setprofile(None)
    pathlib.Path(record).write_text(json.dumps(events))


def compare(observer, python, entry, root):
    entry = pathlib.Path(entry).resolve()
    # 绝不把本工具的验证字段升格为原生运行结果。
    report = json.loads(subprocess.check_output([observer, str(entry), root]))
    assert not report["module_effects_verified"] and not report["runtime_verified"]
    with tempfile.TemporaryDirectory() as temp:
        log = pathlib.Path(temp) / "events.json"
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        raw = subprocess.run([python, "-B", str(entry)], capture_output=True, env=env)
        traced = subprocess.run(
            [python, "-B", __file__, "child", str(entry), root, str(log)],
            capture_output=True, env=env)
        assert (raw.returncode, raw.stdout, raw.stderr) == (traced.returncode, traced.stdout, traced.stderr)
        assert raw.returncode == 0 and raw.stderr == b""
        actual = json.loads(log.read_text())
    predicted = []
    for event in report["path_events"]:
        kind, data = next(iter(event.items()))
        if kind not in ("Enter", "Exit"):
            continue
        source = report["modules"][str(data)]
        path = entry.parent / pathlib.Path(source["logical_source"]).relative_to("modules")
        predicted.append(["call" if kind == "Enter" else "return", source["name"], str(path)])
    assert predicted == actual, (predicted, actual)
    print(root, len(actual), "模块进出事件；原输出、退出状态与 stderr 相同")


if __name__ == "__main__":
    if sys.argv[1] == "child":
        child(*sys.argv[2:])
    else:
        compare(*sys.argv[1:])

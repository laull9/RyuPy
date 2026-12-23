"""C 只旁录最终异常的构造现场，不补写 traceback，也不能令 B 转绿。"""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

from compare_text import ARCHIVE, OUT, STORE, TEMP, diagnose, gate, prepare


def raw(arm, stage):
    base = OUT / arm
    if stage == "native":
        base /= "onefile/evidence"
    result = json.loads((base / f"{stage}.json").read_bytes())
    if result["exit"] != 1 or result["failure"] is not None or result["raw_streams_complete"] is not True:
        raise ValueError((arm, stage, result))
    return result, gate.streams(base, stage)


def preflight():
    if Path.cwd() != TEMP / "C":
        raise ValueError("not the private C copy")
    for stage in ("jit", "native"):
        result, streams = raw("A", stage)
        diagnose("A", result, streams, None)
    _, expected = raw("B", "jit")
    if (expected != raw("B", "native")[1] or
            not re.fullmatch(rb"[A-Za-z]+Error: [^\r\n]+\n", expected[1])):
        raise ValueError("not a matched pair of unframed failures; no C attribution")
    return expected


def instrument():
    root = Path("runtime/RyuPy.Runtime")

    def insert(name, anchor, extra):
        path = root / name
        data = path.read_text()
        if data.count(anchor) != 1 or data != (TEMP / "B" / path).read_text():
            raise ValueError(path)
        path.write_text(data.replace(anchor, anchor + extra))

    # 只保留构造当刻的公开帧位置，不调用 Attach / PrepareRaise 或读取用户对象。
    insert("PyExceptionBase.cs", "public partial class PyBaseException : Exception\n{", """
    internal readonly PyStackFrame[] Observation = SnapshotForProbe();
    private static PyStackFrame[] SnapshotForProbe()
    {
        var frames = new PyStackFrame[PyTraceback.CaptureDepth()];
        for (int i = 0; i < frames.Length; ++i)
            frames[i] = PyTraceback.GetCallerLocation(i + 1);
        return frames;
    }
""")
    # 只报告最终传到 Report 的同一对象；不用“最近一次抛错”推断。
    insert("PyTraceback.cs", "        string formatted = Format(exception);", """
        try
        {
            using var file = new System.IO.FileStream("creation.tsv", System.IO.FileMode.CreateNew);
            using var writer = new System.IO.StreamWriter(file);
            writer.WriteLine(exception.PyTypeName);
            foreach (var frame in exception.Observation)
                writer.WriteLine($"{System.IO.Path.GetFileName(frame.File)}\\t{frame.Line}\\t{frame.Function}");
        }
        catch (System.IO.IOException) { }
        catch (UnauthorizedAccessException) { }
""")


def observe(work, entry, project, paths):
    cli = gate.ROOT / "target/release/ryupy"
    env = {k: os.environ[k] for k in ("PATH", "DOTNET_ROOT", "HOME") if k in os.environ}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1", MSBUILDDISABLENODEREUSE="1",
               DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", UseSharedCompilation="false")
    work.mkdir()
    gate.run_process([cli, "--native", "run", "-I", *paths, entry], work, env,
                     work / "jit", 120, work, check=False)
    runtime, = gate.ROOT.glob("target/release/build/ryupy-driver-*/out/dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll")
    deployed = list((entry.parent / "__pycache__" / entry.stem).rglob("RyuPy.Runtime.dll"))
    if not deployed or any(gate.sha256(dll) != gate.sha256(runtime) for dll in deployed):
        raise ValueError("wrong JIT runtime")
    case = work / "onefile"
    evidence = case / "evidence"
    evidence.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=case) as temp:
        workspace = Path(temp)
        local = workspace / "sources"
        (local / "_dist").mkdir(parents=True)
        name = "click-8.1.7"
        shutil.copytree(STORE / name, local / name)
        shutil.copyfile(STORE / "_dist" / ARCHIVE, local / "_dist" / ARCHIVE)
        _, paths = gate.audit_sources(gate.ROOT, local, [project])
        copy = workspace / entry.name
        shutil.copyfile(entry, copy)
        row, binary = gate.build(cli, copy, paths, workspace / "build", evidence, env)
        if not binary or copy.read_bytes() != entry.read_bytes():
            raise ValueError(row)
        gate.relocate(binary, workspace, evidence)
    shutil.copyfile(case / "runtime/cwd/creation.tsv", evidence / "creation.tsv")


def location(work, expected, package):
    sites = []
    for stage, folder in (("jit", work), ("native", work / "onefile/evidence")):
        if raw("C", stage)[1] != expected:
            raise ValueError(f"{stage}: C streams differ from B")
        kind, *stack = (folder / "creation.tsv").read_text().splitlines()
        if kind.encode() != expected[1].split(b":", 1)[0] or not stack:
            raise ValueError("missing or unrelated construction site")
        filename, line, function = stack[0].split("\t")
        if not re.fullmatch(r"[A-Za-z_]+\.py", filename):
            raise ValueError(filename)
        if stack[-1].split("\t")[0] != "click_sample.py":
            raise ValueError("missing entry frame")
        module = gate.ROOT / "tests/projects/entries" / filename if filename == "click_sample.py" else package / filename
        if not 1 <= int(line) <= len(module.read_bytes().splitlines()):
            raise ValueError((filename, line))
        sites.append((filename, line, function, gate.sha256(module), stack))
    if sites[0] != sites[1]:
        raise ValueError("C stacks differ")
    print("C only: terminal exception construction site, not a B traceback:", sites[0])


if __name__ == "__main__":
    expected = preflight()
    project, entry, paths = prepare()
    if sys.argv[1] == "instrument":
        instrument()
    elif sys.argv[1] == "observe":
        work = OUT / "C"
        observe(work, entry, project, paths)
        prepare()
        location(work, expected, Path(paths[0]) / "click")
    else:
        raise ValueError(sys.argv[1])

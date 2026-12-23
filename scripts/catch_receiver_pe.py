"""真实 PE 的双 catch 共同接收者；只解码变异副本，绝不加载，不签发栈观察权限。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
op = runpy.run_path(str(TESTS / "validation/foreach_pe_audit/audit.py"))["op"]
managed = runpy.run_path(str(TESTS / "benchlib/artifact.py"))["verified_managed"]
RT = "[RyuPy.Runtime]RyuPy.Runtime."
PUSH = ("call", RT + "PyTraceback::PushFrameWithOrigin[0;0;3](String,String,Object)->Int64")
RECEIVE = ("call", RT + "PyOps::TracebackReceive[0;0;2](Object,Int64)->Void")
POP = ("call", RT + "PyTraceback::PopTo[0;0;1](Int64)->Void")
ENTER = ("call", RT + "PyErrors::EnterHandler[0;0;1](Object)->Object")


def check(ok, label):
    if not ok:
        raise AssertionError(label)


def inspect(method, normal):
    il = method["IL"]
    code = list(map(op, il))
    indices = {i["Offset"]: n for n, i in enumerate(il)}
    clauses = [r for r in method["EH"] if r["Catch"] in
               (RT + "PyValueError", RT + "PyUnsupportedOperation")]
    check([r["Catch"] for r in clauses] == [RT + "PyValueError", RT + "PyUnsupportedOperation"]
          and all(r["Kind"] == "Catch" for r in clauses)
          and len({(r["TryOffset"], r["TryLength"]) for r in clauses}) == 1, "受保护区")
    check(code.count(PUSH) == 1, "唯一入帧")
    saved = code.index(PUSH) + 1
    store, depth = code[saved]
    check(store == "stloc" and method["Locals"][depth] == "Int64"
          and saved < indices[clauses[0]["TryOffset"]], "深度来源")
    landings, slots, targets = [], set(), set()
    for region in clauses:
        start = region["HandlerOffset"]
        i = indices[start]
        check(code[i][0] == "stloc" and code[i+1][0] == "leave"
              and il[i+2]["Offset"] == start + region["HandlerLength"], "接收跳板")
        landings.append(i)
        slots.add(code[i][1])
        targets.add(indices[code[i+1][1]])
    check(len(set(landings)) == 2 and len(slots) == 1, "异常槽")
    check(code.count(("stloc", depth)) == 1, "深度槽覆写")
    exc, = slots
    check(len(targets) == 1, "绕过接收")
    target, = targets
    ld = ("ldloc", depth)
    q = ("ldloc", exc)
    check(exc != depth and method["Locals"][exc] == "[System.Runtime]System.Object", "异常局部类型")
    check(code[target:target+4] == [q, ld, RECEIVE, ld], "同一异常和深度")
    check(code[target+4:target+6] == [("ldc.i8", "1"), ("add.ovf", None)], "保留接收者")
    store, keep = code[target+6]
    check(store == "stloc" and keep != depth and method["Locals"][keep] == "Int64"
          and code[target+7:target+11] == [("ldloc", keep), POP, q, ENTER], "进入顺序")
    # 自动清理 finally 另存 EnterHandler(None)，只接受它和双落点共享的 EnterHandler(Q)。
    cleanup = [indices[r["TryOffset"]] for r in method["EH"]
               if r["Kind"] == "Catch" and r["Catch"] == RT + "PyBaseException"]
    none = ("call", RT + "PyOps::None[0;0;0]()->Object")
    check(len(cleanup) == 1 and code[cleanup[0]] == none
          and [i for i, op_ in enumerate(code) if op_ == ENTER] == [target+10, cleanup[0]+1],
          "接收与清理入口")
    # 已知两条 leave 是接收前言的唯一普通边；不能靠线性调用顺序掩盖绕过。
    incoming, branches = set(), set()
    for pos, (name, arg) in enumerate(code):
        if name == "switch":
            edges = arg
        elif name == "leave" or (name.startswith("b") and name not in ("box", "break")):
            edges = [arg]
        else:
            edges = []
        for edge in edges:
            dest = indices[edge]
            branches.add(dest)
            check(dest > saved, "入口重入")
            if target <= dest < target + 11:
                check(dest == target, "跳入接收中段")
                incoming.add(pos)
    check(not branches.intersection(landings)
          and incoming == {i+1 for i in landings}
          and target > 0 and code[target-1][0] in ("leave", "br", "throw", "ret"), "接收入口")
    if normal:
        returns = [i for i, ins in enumerate(code) if ins[0] == "ret"]
        check(len(returns) == 1, "正常出口")
        end = returns[0]
        at = end - (2 if code[end-1] == POP else 3)
        check([i for i in range(len(code)) if code[i:i+2] == [ld, POP]] == [at]
              and (at+2 == end or code[at+2][0] == "ldloc")
              and not branches.intersection(range(at+1, end+1)),
              "正常返回才弹当前帧")
    return landings, target, depth


def mutations(method, landings, target, depth):
    # 只改固定宽度的本地指令操作数；副本不参与产品启动、程序加载或发布。
    il = method["IL"]
    second = il[landings[1]]
    width = len(bytes.fromhex(second["Raw"]))
    alternate = {1: bytes([0x0A + depth]) if depth < 4 else None,
                 2: bytes([0x13, depth]), 4: b"\xfe\x0e" + depth.to_bytes(2, "little")}[width]
    yield "异常槽", second, alternate
    yield "保留接收者", il[target+4], b"\x21" + bytes(8)
    leave = il[landings[0]+1]
    old = bytes.fromhex(leave["Raw"])
    delta = il[target+3]["Offset"] - (leave["Offset"] + len(old))
    yield "绕过接收", leave, old[:1] + delta.to_bytes(len(old)-1, "little", signed=True)


def decode(reader, path):
    pe = json.loads(sp.check_output(["dotnet", reader, path], timeout=45))
    check(pe["Sha256"].lower() == sha256(path.read_bytes()).hexdigest(), "解码来源")
    method, = [m for m in pe["Methods"] if re.search(r"::m[0-9]+_caught\[", m["Name"])]
    return method


def probe(reader, source, normal, evidence):
    stem = "caught_return" if normal else "caught_raise"
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        entry, out = folder / (stem + ".py"), folder / "out"
        entry.write_text(source)
        cp = sp.run([sys.executable, "-IBS", entry], cwd=folder, capture_output=True, timeout=30)
        sp.run([ROOT / "target/debug/ryupy", "--native", "build", entry, "-o", out],
               cwd=folder, check=True, timeout=180)
        dll = managed(out, stem)
        check(dll == out / "internal" / (stem + ".dll"), "产品位置")
        runtime = (dll.parent / "RyuPy.Runtime.dll").read_bytes()
        check(runtime == (Path(os.environ["RYUPY_RUNTIME_DIR"]) / "RyuPy.Runtime.dll").read_bytes(),
              "运行库漂移")
        original = dll.read_bytes()
        actual = sp.run([out / stem], cwd=folder, capture_output=True, timeout=30)
        check(actual.returncode == cp.returncode == (0 if normal else 1)
              and actual.stdout == cp.stdout == (b"47\n" if normal else b""), "原程序结果")
        for result in (cp, actual):
            err = result.stderr
            if normal:
                check(not err, "正常流 stderr")
            else:
                check(b"line 8, in caught" in err and b"line 9, in <module>" in err
                      and b"in original" not in err and b"RuntimeError: new" in err, "传播帧")
        method = decode(reader, dll)
        (evidence / (stem + ".json")).write_text(json.dumps(method, indent=2))
        landings, target, depth = inspect(method, normal)
        il = method["IL"]
        print(stem, "source", sha256(source.encode()).hexdigest(), "PE", sha256(original).hexdigest(),
              "runtime", sha256(runtime).hexdigest(), "exit", actual.returncode,
              "landing IL", [il[i]["Offset"] for i in landings], "target", il[target]["Offset"])
        # 真实产物执行已经结束。隔离副本无 dll 名，不经过 Assembly.Load，拒绝必须来自相应断言。
        specimen = folder / "decode-only.bin"
        for reason, ins, replacement in mutations(method, landings, target, depth):
            pos = method["ILFileOffset"] + ins["Offset"]
            old = bytes.fromhex(ins["Raw"])
            check(replacement and len(old) == len(replacement) and replacement != old
                  and original[pos:pos+len(old)] == old, "定长变异前像")
            specimen.write_bytes(original[:pos] + replacement + original[pos+len(old):])
            altered = decode(reader, specimen)
            try:
                inspect(altered, normal)
            except AssertionError as error:
                check(str(error) == reason, (error, reason))
                print(stem, reason, "拒绝", pos, old.hex(), replacement.hex())
            else:
                raise AssertionError("接受了损坏的 PE：" + reason)
        check(dll.read_bytes() == original, "产品不得改写")
        if normal and "RUNNER_TEMP" in os.environ:
            (Path(os.environ["RUNNER_TEMP"]) / "caught-return.bin").write_bytes(original)


if __name__ == "__main__":
    reader = Path(sys.argv[1]).resolve(strict=True)
    evidence = Path(os.environ["E"]) / "catch-receiver"
    evidence.mkdir()
    fixture = (ROOT / "crates/ryupy-driver/tests/catch_traceback.rs").read_text()
    literal, = re.findall(r"^const SOURCE: &str = (.*);$", fixture, re.M)
    source = json.loads(literal)
    check(sha256(source.encode()).hexdigest() ==
          "0af450e9967486ecae249f963e880d4d0a8d8ef8e66d28c58aad2a48e87f768a", "原样例漂移")
    probe(reader, source, False, evidence)
    probe(reader, source.replace("raise RuntimeError('new')\ncaught()",
                                 "return 47\nprint(caught())"), True, evidence)

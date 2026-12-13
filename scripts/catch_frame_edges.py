"""固定 caught_return 样例的真实 PE 入口/直调证据；不加载变异，不授予任何帧访问权限。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

gate = runpy.run_path(str(Path(__file__).with_name("catch_receiver_pe.py")))
op, check, RT = gate["op"], gate["check"], gate["RT"]
entry_row = runpy.run_path(str(gate["TESTS"] / "validation/generator_product/product_contract.py"))["entry_row"]
GEN = "RyuPy.Generated.Module::"
VOID = "[0;0;0]()->Void"
FUNC = "[0;0;1]([System.Runtime]System.Object)->[System.Runtime]System.Object"
LOAD = ("call", RT + "PyErrors::LoadName[0;0;2](Object,String)->Object")


def body(m):
    return list(map(op, m["IL"]))


def definition(methods, ins, operation):
    # 解码出的名字不是凭证。定位原始 MethodDef 行并核签名；MemberRef 不得替代。
    raw = bytes.fromhex(ins["Raw"])
    token = int.from_bytes(raw[-4:], "little")
    row = token & 0xffffff
    check(ins["Op"] == operation and token >> 24 == 6 and 1 <= row <= len(methods)
          and raw[:-4] == {"call": b"\x28", "ldftn": b"\xfe\x06"}[operation], "非定义行")
    target = methods[row-1]
    check(target["Name"] == ins["Arg"], "定义与引用不一致")
    return target


def direct(methods, owner, target, label):
    seq = body(owner)
    sites = [i for i, (name, value) in enumerate(seq)
             if name == "call" and value.startswith(GEN)]
    check(len(sites) == 1, "遗漏直调")
    i = sites[0]
    call = owner["IL"][i]
    check(definition(methods, call, "call") is target, "直调错边")
    check(i >= 5 and seq[i-5][0] == "ldsfld" and seq[i-4:i-2] == [("ldstr", label), LOAD]
          and seq[i-2][0] == "stloc" and seq[i-1] == ("ldloc", seq[i-2][1]), "函数来源传参")
    check(seq.count(gate["PUSH"]) == 1 and seq.index(gate["PUSH"]) < i-5, "调用前未入帧")
    callee = body(target)
    check(callee.count(gate["PUSH"]) == 1 and callee[0][0] == "ldstr" and callee[1] == ("ldstr", label)
          and callee[2:4] == [("ldarg", 0), gate["PUSH"]]
          and callee[4][0] == "stloc" and target["Locals"][callee[4][1]] == "Int64", "被调入口")
    middle = {ins["Offset"] for ins in owner["IL"][i-4:i+1]}
    for name, arg in seq:
        if name == "switch":
            check(not middle.intersection(arg), "跳入直调")
        elif name == "leave" or (name.startswith("b") and name not in ("box", "break")):
            check(arg not in middle, "跳入直调")
    return call


def topology(methods, main):
    index = {m["Name"]: m for m in methods}
    check(len(index) == len(methods) and main["Name"] == GEN + "Main[0;0;1](String[])->Int32", "真实入口")
    c = body(main)
    check(c[0][0] == "ldstr" and c[1] == ("call", RT + "PyTraceback::SetFile[0;0;1](String)->Void")
          and c[2][0] == "ldstr" and c[3] == ("ldarg", 0)
          and c[4] == ("call", RT + "PySystem::InitializeCompiledBase[0;0;2](String,String[])->Void")
          and c[8][0] == "leave", "非纯原生入口")
    init, _, run = [definition(methods, inst, "call") for inst in main["IL"][5:8]]
    check(c[5:8] == [("call", GEN + n + VOID) for n in
                     ("__init_functions", "__init_class_factories", "__run_main")]
          and body(run) == [("call", RT + "PyModules::RunMain" + VOID), ("ret", None)], "入口调用顺序")
    c = body(init)
    registration = RT + "PyModules::RegisterSourceLocated[0;0;10](String,String,String,Int64,String,Boolean,Boolean," + ",".join(
        RT + name for name in ["PyModuleInit", "PyModuleGet", "PyModuleSet"]) + ")->Void"
    check(c.count(("call", registration)) == 1, "唯一源码登记")
    i = c.index(("call", registration))
    check(i >= 16 and c[i-16] == ("ldstr", "__main__") and c[i-9][0] == "ldnull"
          and c[i-7] == ("newobj", RT + "PyModuleInit::.ctor[32;0;2](Object,IntPtr)->Void"), "入口委托")
    root = definition(methods, init["IL"][i-8], "ldftn")
    c = body(root)
    create = ("call", RT + "PyTraceback::CreateModuleExecutionSourceWithCode[0;0;2](Object,Object)->Object")
    check(c.count(create) == 1 and c.count(gate["PUSH"]) == 1, "来源前言")
    i = c.index(create)
    check(i >= 2 and c[i-2][0] == "ldsfld" and c[i-1][0] == "ldnull" and c[i+1][0] == "stloc"
          and c[i+4:i+6] == [("ldloc", c[i+1][1]), gate["PUSH"]], "实际模块激活")
    parent = index[GEN + "m0_caught" + FUNC]
    child = index[GEN + "m0_original" + FUNC]
    outer = direct(methods, root, parent, "caught")
    inner = direct(methods, parent, child, "original")
    gate["inspect"](parent, True)  # 同一份 PE：双落点、接收、d+1、清理及正常返回弹 d。
    for region in parent["EH"]:
        if region["Catch"] not in (RT + "PyValueError", RT + "PyUnsupportedOperation"):
            continue
        check(region["TryOffset"] <= inner["Offset"] < region["TryOffset"] + region["TryLength"],
              "调用不在受保护区域")
    return root, parent, outer, inner


if __name__ == "__main__":
    reader = Path(sys.argv[1]).resolve(strict=True)
    evidence = Path(os.environ["E"])
    source = Path(os.environ["RUNNER_TEMP"]) / "caught-return.bin"
    original = source.read_bytes()
    sha = sha256(original).hexdigest()
    check(re.search(r"(?m)^caught_return source 9b9cf12878a8b852bbf23b5e2709962b610d90000676b11a36bf2ede37f7d777 PE "
                    + sha + " runtime ", (evidence / "receiver.log").read_text()), "非同一正例")

    def verify(path, record=False):
        pe = json.loads(subprocess.check_output(["dotnet", reader, path], timeout=45))
        raw = path.read_bytes()
        check(pe["Sha256"].lower() == sha256(raw).hexdigest(), "解码不符")
        methods = pe["Methods"]
        main = methods[entry_row(raw)]
        if record:
            (evidence / "catch-edges.json").write_text(json.dumps(dict(
                sha=sha, entry=entry_row(raw), methods=methods), indent=2))
        return topology(methods, main)

    root, parent, outer, inner = verify(source, True)
    print(sha, root["Name"], outer["Offset"], outer["Arg"], inner["Offset"], inner["Arg"])
    for owner, site, wrong in ((root, outer, inner), (parent, inner, outer)):
        pos = owner["ILFileOffset"] + site["Offset"]
        expected = bytes.fromhex(site["Raw"])
        check(original[pos:pos+5] == expected, "直调变异前像")
        # 同宽替换：移除 call 但保持净栈效应，或换成另一同参同返回目标。
        altered = source.with_name("edges-decode-only.bin")
        for reason, patch in (("遗漏直调", b"\x26\x14\x00\x00\x00"),
                              ("直调错边", bytes.fromhex(wrong["Raw"]))):
            check(len(patch) == 5 and expected != patch, "直调变异宽度")
            altered.write_bytes(original[:pos] + patch + original[pos+5:])
            try:
                verify(altered)
            except AssertionError as error:
                check(str(error) == reason, (error, reason))
                print("拒绝", reason, pos, expected.hex(), patch.hex())
            else:
                raise AssertionError("错误边被接受")
    check(source.read_bytes() == original, "原件漂移")

"""A 必须重现已有差异，B 必须逐字节修复；此门不授权性能晋升。"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "capture_order" / "check.py"
if sha256(OLD.read_bytes()).hexdigest() != "30c7a439dbc94117a8a9770d0ed207c196def658894a293ab2f4b52814f1eeb2":
    raise ValueError("driver drift")
spec = importlib.util.spec_from_file_location("order_baseline", OLD)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
EXTRA = {
    "bound_owner": "get|arg 0|worker True 0|get|arg 1|worker True 1|get|arg 2|worker True 2",
    "reentry": "arg 2|arg 1|arg 0|last 0|middle 1|old 2|arg 0|last 0|reset|last 3|middle 4",
}
ORIGINAL = {
    "plain": "23f9a38a025a82d08579a0af6275a6190bea04612ae6d125adf188e7dc6bc534",
    "shadow": "82af57d55c440d8f6d17f3e3ae616c70b18c490eb9ece5df0ae62a335b1253af",
    "missing": "8d14f6c8bf38fb6ca9a20eac856146d8688374d6c2ca14d69a8554e0d8db095b",
    "getattr": "70710a639e01c9ccceae4f3495ba0eb6cb3585b48353fec16cfac132c5c10103",
    "getattribute": "e26a40b3f32aac12fd2d6afe0e86aad73169f84447990efa18937a2e0b82300f",
    "descriptor": "5843ac88a2ed5f6851a49ded26bf6652201fdaa3e1376a399bf634289e96914f",
    "module_target": "5e245f1846533cc609dc18c22ff62d53c5606d8967e0b8faaeadf8e8a8b71ec6",
    "text": "13c60358467b01162d1157c7423ad1c9bf7a4ac3ea7cb136d9f01573c4a9c242",
    "containers": "3a6fe2c06680cb597e0b9f5f1d572e0b8021a5ccb75787391cdb8c16963a93eb",
}


def accepted(lane, name, outcome):
    if name == "getattribute":
        return outcome == "hir-getattribute"
    if lane == "A" and name in EXTRA:
        # 新反例不预设旧版行为，但只认执行成功有事件的臂，原始输出另存。
        return outcome in ("match", "unexpected-events")
    if lane == "A" and name in check.LATE:
        return outcome == "late-lookup"
    return outcome == "match"


def main():
    lane = sys.argv.pop(1)
    out = Path(sys.argv[2]).resolve()
    if lane not in {"A", "B"} or set(ORIGINAL) != set(check.EXPECTED):
        raise ValueError("invalid trial")
    for name, digest in ORIGINAL.items():
        if check.gate.sha256(OLD.parent / (name + ".py")) != digest:
            raise ValueError(name)
    # 复用冻结版的进程、CP 输入、JIT DLL、独占 OneFile 与搬迁检查。仅扩展样本和判定。
    source_check = check.check

    def run_case(name, *args):
        check.HERE = HERE if name in EXTRA else OLD.parent
        return source_check(name, *args)

    check.check = run_case
    check.EXPECTED.update(EXTRA)
    check.acceptable = lambda name, outcome: accepted(lane, name, outcome)
    check.main()
    report = json.loads((out / "report.json").read_bytes())
    if report["failed"] or set(report["cases"]) != set(ORIGINAL) | set(EXTRA):
        raise ValueError("incomplete")
    if report["oracle_only"]:
        return
    for name, row in report["cases"].items():
        for mode in ("jit", "onefile"):
            if not accepted(lane, name, row[mode]):
                raise ValueError((name, mode, row))
    if lane == "B":
        other = json.loads((out.parent / "A/report.json").read_bytes())
        if report["runtime"] == other["runtime"] or report["python"] != other["python"]:
            raise ValueError("unverified lane identities")
        for name, row in report["cases"].items():
            if row["source"] != other["cases"][name]["source"]:
                raise ValueError("source mismatch")


if __name__ == "__main__":
    main()

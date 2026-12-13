"""复验真实输出与字节归属；不推断耗时、提升或执行授权。"""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import SEEDS, VECTOR, FULL, require, verify


def sha(data):
    return hashlib.sha256(data).hexdigest()


DIGEST = {
    17: "a413bdee6d34ae5b1eab6c7260400b2569a0303ca3861ecaac3494747d114f51",
    25: "431ca3b057a842da937c399c76d88f52e851e12a8bb91aec9fca967aad45321d",
    73: FULL,
}


def body(row):
    return next(c[3:] for c in row["cells"] if c[:2] == ["Parse", "Body"])


def sequence(read):
    vector = json.loads(read("vector.json"))
    require(len(vector) == 73 and sha(b"".join(map(bytes.fromhex, vector))) == VECTOR, "向量")
    docs = {}
    images = None
    for tag, count in [("cp", 73), ("off2", 73), ("phase2", 73), ("ops8", 17), ("ops16", 25), ("ops64", 73)]:
        receipt = json.loads(read(tag+"/receipt.json"))
        require(not read(tag+"/stderr") and receipt["seeds"] == SEEDS[:count]
                and receipt["digest"] == DIGEST[count], tag + " 输出或种子")
        lines = read(tag+"/stdout").splitlines(keepends=True)
        require(sha(b"".join(lines)) == receipt["digest"] and
                [sha(b) for b in lines] == vector[:count], "逐行响应")
        if tag == "cp":
            continue
        images = images or receipt["mapped"]
        require(images == receipt["mapped"] and set(images) == {"batch_report.dll", "RyuPy.Runtime.dll"}, "映像")
        if tag == "off2":
            continue
        d = json.loads(read(tag+"/probe.json"))
        verify(d, count, tag != "phase2", receipt["pid"], receipt["nonce"])
        if tag != "phase2":
            docs[count] = d
    return docs, images


def ledger(doc):
    require(doc["error"] is None and doc["ops"] is True and doc["parse_body_version"] == 1, "归属观测无效")
    labels = doc["definitions"]
    require([x[0] for x in labels] == list(range(1, len(labels) + 1))
            and all(len(x) == 5 and all(isinstance(k, str) and k for k in x[1:4])
                    and type(x[4]) is int and x[4] > 0 for x in labels), "定义")
    require(len(doc["parse_body"]) == len(doc["rows"]), "帧账截断")
    for row, bill in zip(doc["rows"], doc["parse_body"]):
        ids = [r[0] for r in bill]
        require(ids and ids[0] == 0 and ids == sorted(set(ids)) and ids[-1] <= len(labels), "ID/未知项")
        require(all(len(x) == 4 and all(type(v) is int and v >= 0 for v in x)
                    and x[1] == x[2] for x in bill), "定义进出")
        require([sum(x[i] for x in bill) for i in (3, 1, 2)] + [0] == body(row), "Body 不守恒")


def report(root):
    docs, images = sequence(lambda p: (root / p).read_bytes())
    manifest = json.loads((root / "manifest.json").read_bytes())
    require(images == manifest["mapped"], "分析程序集串线")
    for d in docs.values():
        ledger(d)
    d = docs[73]
    halves = [[0] * (len(d["definitions"])+1) for _ in range(2)]
    all_bytes = [0, 0]
    for i, (bill, row) in enumerate(zip(d["parse_body"][9:], d["rows"][9:])):
        part = i // 32
        all_bytes[part] += row["bytes"]
        for k, _, _, size in bill:
            halves[part][k] += size
    costs = [sum(v) for v in zip(*halves)]
    require(sum(costs) > 0, "没有 Parse.Body")
    reasons = []
    for n in (17, 25):
        other = docs[n]
        if other["definitions"] != d["definitions"] or other["parse_body"] != d["parse_body"][:n]:
            reasons.append(f"prefix-{n}-unmatched")
    if 10 * costs[0] > 3 * sum(costs):
        reasons.append("unknown-over-30pct")
    result = dict(scope="JIT current thread Parse.Body residual only", promotion=False,
                  cpu_time=None, dynamic_execution="unverified", status="unresolved" if reasons else "diagnostic-only",
                  reasons=reasons, total_bytes=all_bytes, parse_body_bytes=[sum(t) for t in halves],
                  unknown_bytes=[t[0] for t in halves], candidates=[])
    if not reasons:
        for i in sorted(range(1, len(costs)), key=lambda k: -costs[k]):
            if costs[i]:
                result["candidates"].append(dict(definition=d["definitions"][i-1], bytes=[t[i] for t in halves]))
    print(result["status"], reasons, "unknown", costs[0], "Parse.Body", sum(costs), "total", sum(all_bytes))
    return result


if __name__ == "__main__":
    root = Path(sys.argv[1])
    (root / "summary.json").write_text(json.dumps(report(root), ensure_ascii=False, indent=2))

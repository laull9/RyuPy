"""在 CI 新建的 git archive 内试验；变动前核验所有来源与所有拟写入字节。"""
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys


BASE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve(strict=True)
if ROOT == BASE.parents[2] or (ROOT / ".git").exists() or ROOT.name != "candidate":
    raise ValueError("temporary git archive required")


def check(path):
    f = ROOT / path
    if f.resolve() != f or not f.is_relative_to(ROOT):
        raise ValueError(path)
    return f


spec = json.loads((BASE / "sites.json").read_text())
evidence = {"before": {}, "after": {}}
for name, blob in spec["sources"].items():
    data = check(name).read_bytes()
    if sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != blob:
        raise ValueError("input drift: " + name)
    evidence["before"][name] = blob

files = {}
for name, before, after in spec["replace"]:
    if name not in spec["sources"]:
        raise ValueError(name)
    content = files.get(name, check(name).read_text())
    if content.count(before) != 1:
        raise ValueError("ambiguous site: " + name)
    files[name] = content.replace(before, after)
for name, source in spec["new"].items():
    if name in files or check(name).exists() or not source.isidentifier():
        raise ValueError(name)
    files[name] = (BASE / (source + Path(name).suffix)).read_text()
for name, data in files.items():
    evidence["after"][name] = sha256(data.encode()).hexdigest()
if evidence["after"] != spec["outputs"]:
    raise ValueError("candidate digest drift")
for name, data in files.items():
    file = check(name)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data.encode())
print(json.dumps(evidence, indent=2))

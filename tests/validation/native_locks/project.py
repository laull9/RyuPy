"""在固定归档副本内投影；不改实际检出和冻结项目集。"""
from hashlib import sha256
import os
from pathlib import Path

here = Path(__file__).resolve().parent
root = Path.cwd().resolve()
assert __debug__ and root == Path(os.environ["LOCK_TRIAL"]).resolve()
assert root.is_relative_to(Path(os.environ["RUNNER_TEMP"]).resolve())
assert not (root / ".git").exists() and root != here.parents[2]
changes = {
    "PyThreadIdentity.cs": ("a6c744e058fee1354e65921558418010974c0a75bdebab31b171ec95dea35cd5",
                            '        ["_local"] = PyThreadLocal.Type,', '''        ["LockType"] = PyNativeLock.Type,
        ["allocate_lock"] = PyNativeFunctions.Create("allocate_lock", [], [], 0, static _ => new PyNativeLock()),'''),
    "PyObject.cs": ("1330a6737d19c87631f122509beb2a9867d2e89b3bbfe61cfe7ed2f8c4542167",
                    "        PyThreadLocal => PyThreadLocal.Type,", "        PyNativeLock => PyNativeLock.Type,"),
}
pending = {}
for line in (here / "sources.txt").read_text().splitlines():
    rel, post = line.split()
    dst = root / rel
    assert dst.resolve() == dst and dst.is_relative_to(root) and dst not in pending
    if dst.name in changes:
        pre, anchor, extra = changes[dst.name]
        assert sha256(dst.read_bytes()).hexdigest() == pre
        text = dst.read_text()
        assert text.count(anchor) == 1
        data = text.replace(anchor, anchor + "\n" + extra).encode()
    else:
        assert not dst.exists() and not dst.is_symlink()
        data = (here / dst.name).read_bytes()
    assert sha256(data).hexdigest() == post, rel
    pending[dst] = data
assert len(pending) == 4
for dst, data in pending.items():
    dst.write_bytes(data)
    print(sha256(data).hexdigest(), dst.relative_to(root))

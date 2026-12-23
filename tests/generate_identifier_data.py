"""使用固定 CPython 的公开判定生成码点事实表；来源和许可见 third_party/python。"""
import argparse
import hashlib
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "runtime/RyuPy.Runtime/PyIdentifierData.cs"


def generate():
    if (sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13)
            or unicodedata.unidata_version != "15.0.0"):
        raise RuntimeError("requires CPython 3.12.13, Unicode 15.0.0")
    states = bytes((ch.isidentifier() << 1) | ("_" + ch).isidentifier()
                   for ch in map(chr, range(0x110000)))
    print("CPython start/continue SHA256", hashlib.sha256(states).hexdigest())
    # 只登记非 ASCII 状态变化点；低位为续接、次低位为起首。
    changes = [(cp << 2) | states[cp] for cp in range(128, len(states))
               if cp == 128 or states[cp] != states[cp - 1]]
    lines = [
        "// 由 tests/generate_identifier_data.py 生成；CPython 3.12.13 / Unicode 15.0.0。",
        "// 按码点排序：(起点 << 2) | (可起首 << 1) | 可续接。来源许可见 third_party/python。",
        "namespace RyuPy.Runtime;",
        "",
        "internal static class PyIdentifierData",
        "{",
        "    internal static System.ReadOnlySpan<int> Changes =>",
        "    [",
    ]
    for i in range(0, len(changes), 12):
        lines.append("        " + ", ".join(map(hex, changes[i:i + 12])) + ",")
    return "\n".join([*lines, "    ];", "}", ""]).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    data = generate()
    if parser.parse_args().check:
        if OUTPUT.read_bytes() != data:
            raise SystemExit("identifier data differs from pinned CPython")
    else:
        OUTPUT.write_bytes(data)

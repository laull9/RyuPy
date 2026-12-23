"""仅生成 3.12.13 地区名用的事实表；CPython 原文许可和来源见 third_party/python。"""
import argparse
import encodings.aliases
import itertools
import json
import locale
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime/RyuPy.Runtime"
HEADER = """// 由 tests/generate_locale_data.py 生成，勿手工修改。
// CPython 3.12.13 / Unicode 15.0.0，来源及许可见 third_party/python。
namespace RyuPy.Runtime;

"""


def aliases():
    # 不暴露、也不读取可变的宿主系统别名。分组只影响排版，不对表项二次归一。
    yield "internal static class PyLocaleAliases\n{"
    for name, table in (("Locale", locale.locale_alias), ("Encoding", locale.locale_encoding_alias),
                        ("Codec", encodings.aliases.aliases)):
        yield f"    internal static string? {name}(string key) => key switch\n    {{"
        quote = lambda value: json.dumps(value, ensure_ascii=False)
        items = sorted(table.items())
        for i in range(0, len(items), 3):
            yield "        " + " ".join(f"{quote(k)} => {quote(v)}," for k, v in items[i:i + 3])
        yield "        _ => null,\n    };"
    yield "}"


def lower_facts(cp):
    # Unicode 15 中唯一的多码点小写映射是 İ。用词尾 Σ 的上下文区分：
    # 前置 c 即可构成词尾（1），需再前置 A 则 c 被跳过（2），否则阻断（0）。
    c = chr(cp)
    mapped = c.lower()
    if len(mapped) > 1 and not (c == "İ" and mapped == "i\u0307"):
        raise RuntimeError("多码点小写映射已变化")
    context = 1 if (c + "Σ").lower().endswith("ς") else 2 if ("A" + c + "Σ").lower().endswith("ς") else 0
    return ord(mapped[0]) - cp, context


def lower_table():
    yield "internal static class PyLocaleLowerData\n{"
    yield "    // 闭区间起止、小写首码点偏移、词尾上下文分类。"
    yield "    internal static readonly int[] Ranges = ["
    rows = []
    for (delta, context), group in itertools.groupby(range(0x110000), lower_facts):
        if delta or context:
            lo = next(group)
            hi = max(group, default=lo)
            rows.append(f"{lo},{hi},{delta},{context},")
    for i in range(0, len(rows), 5):
        yield "        " + " ".join(rows[i:i + 5])
    yield "    ];\n}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if (sys.implementation.name != "cpython" or sys.version_info[:3] != (3, 12, 13)
            or unicodedata.unidata_version != "15.0.0"):
        raise RuntimeError("需要 CPython 3.12.13 / Unicode 15.0.0")
    for filename, parts in (("PyLocaleAliases.cs", aliases()), ("PyLocaleLowerData.cs", lower_table())):
        path = RUNTIME / filename
        text = HEADER + "\n".join(parts) + "\n"
        if args.check:
            if path.read_text(encoding="utf-8") != text:
                raise RuntimeError(f"数据不匹配：{path}")
        else:
            path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

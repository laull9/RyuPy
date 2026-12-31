"""Generate only the independent UCD15 general-category table from pinned local data.
Default verifies exact committed outputs; --write replaces only these two generated files.
No download or host Unicode classification. CPython is a build-time independent oracle.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
UCD = ROOT / "third_party/unicode/15.0.0"
TABLE = ROOT / "runtime/RyuPy.Runtime/PyUnicodeCategoryTable.cs"
MANIFEST = UCD / "category-manifest.json"
SOURCES = {
    "UnicodeData.txt": "806e9aed65037197f1ec85e12be6e8cd870fc5608b4de0fffd990f689f376a73",
    "LICENSE.txt": "e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96",
}
URLS = {
    "UnicodeData.txt": "https://www.unicode.org/Public/15.0.0/ucd/UnicodeData.txt",
    "LICENSE.txt": "https://www.unicode.org/license.txt",
}
NAMES = ("Cn", "Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Mc", "Me", "Nd", "Nl", "No", "Pc", "Pd", "Ps", "Pe", "Pi", "Pf", "Po", "Sm", "Sc", "Sk", "So", "Zs", "Zl", "Zp", "Cc", "Cf", "Cs", "Co")
EXPECTED = "8085160539536024cb99f586e60b6ea9ee9db67d8c95201969ac34657016c1af"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def checked_bytes(name):
    data = (UCD / name).read_bytes()
    if sha(data) != SOURCES[name]:
        raise SystemExit("pinned source digest mismatch: " + name)
    return data

def parse(data):
    values = bytearray(0x110000)
    seen = {"Cn"}
    previous = -1
    first = None
    records = pairs = 0
    for line in data.decode("utf-8").splitlines():
        fields = line.split(";")
        if len(fields) != 15:
            raise SystemExit("invalid UnicodeData record")
        point, name, category = int(fields[0], 16), fields[1], fields[2]
        if not previous < point < len(values) or category not in NAMES:
            raise SystemExit("invalid codepoint or category")
        previous = point
        value = NAMES.index(category)
        seen.add(category)
        records += 1
        if name.endswith(", First>"):
            if first is not None:
                raise SystemExit("nested UnicodeData range")
            first = point, name[:-8], value
        elif name.endswith(", Last>"):
            if first is None or first[1:] != (name[:-7], value):
                raise SystemExit("unmatched UnicodeData range")
            values[first[0]:point + 1] = bytes([value]) * (point - first[0] + 1)
            first = None
            pairs += 1
        else:
            if first is not None:
                raise SystemExit("unclosed UnicodeData range")
            values[point] = value
    if first is not None or records != 34924 or pairs != 18 or seen != set(NAMES):
        raise SystemExit("pinned UnicodeData record counts differ")
    return values, records, pairs

def verify(values):
    digest = hashlib.sha256()
    actual_names = set()
    for point, value in enumerate(values):
        actual = unicodedata.category(chr(point))
        if actual != NAMES[value]:
            raise SystemExit("CPython category mismatch at U+%X" % point)
        actual_names.add(actual)
        digest.update(actual.encode("ascii"))
    result = digest.hexdigest()
    if actual_names != set(NAMES) or result != EXPECTED:
        raise SystemExit("independent CPython category digest mismatch")
    return result

def ranges(values):
    result = []
    start = 0
    while start < len(values):
        value = values[start]
        end = start
        while end + 1 < len(values) and values[end + 1] == value:
            end += 1
        if value:
            result.append((start, end, value))
        start = end + 1
    if len(result) != 3300:
        raise SystemExit("pinned category interval count differs")
    return result

def render(rows):
    lines = [
        "// Generated from pinned UnicodeData.txt (UCD 15.0.0); see category-manifest.json.",
        "// Generator: tests/generate_unicode_category.py; no host Unicode classification.",
        "namespace RyuPy.Runtime;", "",
        "internal static class PyUnicodeCategoryTable", "{",
        "    internal static readonly string[] Names =", "    [",
        "        " + ", ".join('"' + name + '"' for name in NAMES),
        "    ];",
        "    // Non-default closed ranges: start, end, category index. Unlisted means Cn.",
        "    internal static readonly int[] Ranges = [",
    ]
    for offset in range(0, len(rows), 6):
        lines.append("        " + ", ".join(
            f"0x{a:X}, 0x{b:X}, {value}" for a, b, value in rows[offset:offset + 6]) + ",")
    lines.extend(["    ];", "}"])
    if len(lines) > 600:
        raise SystemExit("generated category table exceeds source line limit")
    return ("\n".join(lines) + "\n").encode("utf-8")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if sys.version_info[:3] != (3, 12, 13) or unicodedata.unidata_version != "15.0.0":
        raise SystemExit("requires fixed CPython 3.12.13 / UCD15.0.0")
    data = checked_bytes("UnicodeData.txt")
    checked_bytes("LICENSE.txt")
    values, records, pairs = parse(data)
    digest = verify(values)
    rows = ranges(values)
    table = render(rows)
    manifest = {
        "python": "3.12.13", "unicode": "15.0.0", "property": "General_Category",
        "verified_codepoints": len(values), "categories": len(NAMES),
        "source_records": records, "source_range_pairs": pairs,
        "nondefault_ranges": len(rows), "behavior_sha256": digest,
        "source_urls": URLS, "source_sha256": SOURCES,
        "generated_sha256": sha(table),
    }
    encoded = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    for path, expected in [(TABLE, table), (MANIFEST, encoded)]:
        if args.write:
            path.write_bytes(expected)
        elif not path.is_file() or path.read_bytes() != expected:
            raise SystemExit("generated file differs: " + str(path.relative_to(ROOT)))
    print(json.dumps(manifest, indent=2))

if __name__ == "__main__":
    main()

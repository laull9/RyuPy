"""只按同次 GNU 符号的非歧义机器码区间记叶 PC；不把最近标签或 BCI 当作调用栈。"""
from bisect import bisect_right
from collections import defaultdict
import re
import xml.etree.ElementTree as ET

from general_projects.onnx_cpu.symbols.proof import crc_check, debuglink, elf, tool


def category(symbol):
    # 仅有普通源码版本的已知名称；例：PyText.Length/OffsetOf/At 和 PyRegexText 的坐标处理。
    if not symbol:
        return "unknown"
    if re.search(r"_PyText__(?:At|Length|OffsetOf|CodePointWidth)(?:_|$)|_PyRegexText__(?:_?ctor|Point|get_Item|get_Length)(?:_|$)", symbol):
        return "coordinate_candidates"
    if re.search(r"_Py(?:Encoding|Codec\w*|Text\w*)__(?:Decode|Encode)|_System_Text_\w*(?:Encoding|Decoder|Encoder)__", symbol):
        return "codec"
    if re.search(r"_PyRegex\w*__|_PySre\w*__|_System_Text_RegularExpressions_", symbol):
        return "regex"
    if re.search(r"_Py(?:Pic|Signature|Call\w*|NativeCall\w*)__|_Py\w*__(?:Call|Bind|GetAttr|SetAttr|Lookup|FlattenArgs)", symbol):
        return "dispatch"
    if re.search(r"_Py(?:Class|Object|Instance|Dict|Set|List|Tuple|Iter\w*|Slice|Int|Float|Value)__|_PyOps__(?:GetItem|SetItem)", symbol):
        return "objects"
    if re.search(r"_Py(?:Text|String|Unicode)\w*__|_System_(?:String|Char|SpanHelpers)__", symbol):
        return "other_text"
    if re.search(r"^Rhp?(?:New|Alloc)|_GC_Allocate|GCHeap.*Alloc|gc_heap.*allocat", symbol):
        return "allocation_helpers"
    if re.search(r"^Rhp?Collect|(?:gc_heap|GCHeap).*(?:collect|GarbageCollect|mark_phase|plan_phase|relocate_phase|compact_phase|sweep_phase)", symbol):
        return "gc_direct"
    if "_Py" in symbol:
        return "other_runtime"
    if "_Generated_Module__" in symbol:
        return "compiled_body_unmapped"
    return "other_resolved"


def ranges(symbols, frames):
    # ILC 的部分符号无 st_size。仅接受同起点唯一 FDE；绝不填满到下一方法的空洞。
    ends = defaultdict(set)
    for a, b in re.findall(r"\bFDE\b[^\n]*?\bpc=([0-9a-f]+)\.\.([0-9a-f]+)", frames):
        ends[int(a, 16)].add(int(b, 16))
    names = defaultdict(set)
    for line in symbols.splitlines():
        m = re.fullmatch(r"([0-9a-f]+) (?:([0-9a-f]+) )?[tT] (.+)", line)
        if not m:
            continue
        a, n, name = m.groups()
        start, size = int(a, 16), int(n or "0", 16)
        end = start + size if size else next(iter(ends[start])) if len(ends[start]) == 1 else start
        names[start].add((name, end, "size" if size else "fde"))
    keys = sorted(names)
    index, prior = [], 0
    for start in keys:
        values = names[start]
        stop = max(item[1] for item in values)
        if len(values) == 1 and start >= prior and start < stop:
            index.append(next(iter(values)))
        else:
            index.append(("", 0, "unknown"))
        prior = max(prior, stop)

    def lookup(pc):
        if not pc:
            return "", "external"
        i = bisect_right(keys, pc) - 1
        if i >= 0:
            name, end, source = index[i]
            if pc < end:
                return name, source
        return "", "unknown"
    return lookup


def qualify(app, proof, receipt, sha):
    base = ET.parse(proof / "Host.csproj").findtext(".//AssemblyName")
    dbg = app.parent / "internal" / (base + ".dbg")
    identity, crc = debuglink(app, dbg.name)
    crc_check(dbg, crc)
    table, debug_id = elf(dbg)
    assert identity == debug_id and ".symtab " in table and ".debug_info " in table
    assert receipt["dist"]["internal/" + dbg.name] == sha(dbg)
    try:
        crc_check(dbg, crc ^ 1)
    except ValueError:
        pass
    else:
        raise AssertionError("误认错误的 debuglink CRC")
    nm = tool("nm", "-n", "-S", "--defined-only", "--no-demangle", dbg)
    anchor, = re.findall(r"^([0-9a-f]+) (?:[0-9a-f]+ )?[tT] " + re.escape(base) + r"_Program__Main$", nm, re.M)
    assert tool("addr2line", "-f", "-e", dbg, anchor).splitlines()[0] == base + "_Program__Main"
    lookup = ranges(nm, tool("readelf", "-W", "-wf", app))
    return dict(elf=sha(app), sdk_dbg=sha(dbg), build_id=identity, debuglink_crc32=f"{crc:08x}",
                main=base + "_Program__Main", main_resolution=lookup(int(anchor, 16))[1],
                mismatched_crc_rejected=True), lookup


def selftest():
    lookup = ranges("0010 0005 t A\n0020 t B\n0030 0002 T X\n0030 0002 T Y\n0040 t C",
                    "FDE cie=0 pc=0020..0026")
    assert lookup(0)[1] == "external" and lookup(16) == ("A", "size") and lookup(37) == ("B", "fde")
    assert all(lookup(i)[1] == "unknown" for i in (15, 21, 38, 48, 64))
    assert category("X_PyText__Length") == "coordinate_candidates"
    assert category("X_PyPic__CallMethod1") == "dispatch"
    assert category("X_PyRegexPattern__Run") == "regex"
    assert category("X_PyList__Add") == "objects"

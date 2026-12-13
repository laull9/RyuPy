"""只结算已配对的成功调用。字节是原运算的子集，不叠加到操作账，不推断提速。"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure import CATALOG, VERSION, catalog_files
import review
from check import require, sha


def read(root, name):
    return json.loads((root / name).read_bytes())


def verify(doc, receipt, definitions, sources, ops=None):
    require(doc["pid"] == receipt["pid"] and doc["nonce"] == receipt["nonce"] and
            doc["error"] is None and doc.get("definition_error") is None, "site identity")
    require([d[0] for d in definitions] == list(range(1, len(definitions)+1)), "definition sequence")
    require(len(doc["rows"]) == (len(ops) if ops else 1), "rows")
    require(doc["starts"] == doc["stops"] == int(not ops) and
            (doc["main_bytes"] > 0 if not ops else doc["main_bytes"] == 0), "root")
    for i, row in enumerate(doc["rows"]):
        seen = row["unknown"] + row["excluded"] + row["instance_excluded"]
        keys = set()
        for site, d, line, owner, name, shape, argc, count, attr, bind, failed, unpaired in row["sites"]:
            require(min(site, argc, count, attr, bind, failed, unpaired) >= 0 and
                    0 < d <= len(definitions) and line > 0 and definitions[d-1][1] in sources, "site")
            key = site, d, line, owner, name, shape
            require(key not in keys, "duplicate")
            keys.add(key)
            require(argc == (0 if shape == "-" else len(shape.split(","))), "arity")
            require((owner == "PyRegexPattern" and name in ("match", "search", "fullmatch", "findall", "finditer")
                     and shape in ("str", "str,i64", "str,i64,i64")) or
                    (owner == "PyRegexMatch" and name in ("group", "start", "end", "span")
                     and shape in ("-", "i64", "str")), "owner")
            require((count > 0 and attr > 0) or (count == attr == bind == 0), "pair")
            seen += count + failed + unpaired
        require(seen == row["seen"] and min(row["excluded"], row["unknown"], row["instance_excluded"]) >= 0, "conservation")
        if ops:
            for index, label in [(8, "ObjectAttr"), (9, "Bind")]:
                size = sum(c[3] for c in ops[i]["cells"] if c[:2] == ["Parse", label])
                require(sum(s[index] for s in row["sites"]) <= size, "exceeds " + label)


def bill(rows, denominator, catalog=()):
    hits, read_bytes, bind_bytes, sites = Counter(), Counter(), Counter(), Counter()
    incomplete = unknown = excluded = failed = instances = catalog_hits = catalog_bytes = 0
    for row in rows:
        unknown += row["unknown"]
        excluded += row["excluded"]
        instances += row["instance_excluded"]
        for s in row["sites"]:
            if s[1] in catalog:
                catalog_hits += s[7]
                catalog_bytes += s[8] + s[9]
                continue
            name = ".".join(s[3:5])
            hits[name] += s[7]
            read_bytes[name] += s[8]
            bind_bytes[name] += s[9]
            failed += s[10]
            incomplete += s[11]
            sites[tuple(s[:7])] += s[7]
    methods = {k: dict(count=hits[k], read=read_bytes[k], bind=bind_bytes[k]) for k in sorted(hits)}
    paired = sum(read_bytes.values()) + sum(bind_bytes.values())
    require(0 <= paired + catalog_bytes <= denominator and denominator > 0, "site denominator")
    repeated = sorted({f"{key[3]}.{key[4]}" for key, count in sites.items() if count > 1})
    return dict(denominator=denominator, paired_bytes=paired, methods=methods, repeated=repeated,
                unknown=unknown, excluded=excluded, failed=failed, unpaired=incomplete,
                instance_scope_excluded=instances, catalog_legacy_excluded_hits=catalog_hits,
                catalog_legacy_excluded_bytes=catalog_bytes)


def report(root):
    base = review.report(root)
    docs, _ = review.sequence(lambda p: (root / p).read_bytes())
    manifest = read(root, "manifest.json")
    traces = {}
    for n in (17, 25, 73):
        path = root / ("ops" + str(n-9))
        doc = traces[n] = read(path, "sites.json")
        verify(doc, read(path, "receipt.json"), docs[n]["definitions"], manifest["sources"], docs[n]["rows"])
    flags = list(base["reasons"])
    if any(traces[n]["rows"] != traces[73]["rows"][:n] for n in (17, 25)):
        flags.append("site-prefix-drift")
    batch = bill(traces[73]["rows"][9:], sum(base["total_bytes"]))
    md = root / "markdown"
    witness = read(md, "receipt.json")
    require(witness["cli"] == manifest["cli_sha256"], "cli")
    require(witness["codec_off"]["runtime"] == manifest["mapped"]["RyuPy.Runtime.dll"] and
            witness["codec_off"]["exit"] == 1 and not witness["codec_off"]["created"], "negative")
    require(set(witness["oracles"]) == {"3.9.25", "3.12.13"}, "oracles")
    digests = {v["html"] for v in witness["oracles"].values()}
    for key in ("cp-3.9.25", "cp-3.12.13", "on", "off", "repeat"):
        require({sha(md / (key + ".html"))} == digests, "HTML bytes")
    mappings = witness["runs"]["off"]["mapped"]
    require(set(mappings) == {"__main__", "__main__.dll", "RyuPy.Runtime.dll"} and
            mappings["RyuPy.Runtime.dll"][2] != witness["codec_off"]["runtime"] and
            not (md / "off.json").exists(), "codec B")
    files, _ = catalog_files()
    retained = witness["compiler_source_retention"]
    require(retained["source_free"] is False and retained["version"] == VERSION and
            retained["deployed"] == {"internal/compiler-sources/" + VERSION + "/" + k:
                                    hashlib.sha256(v).hexdigest() for k, v in files.items()}, "catalog bytes")
    catalog = witness["catalog"]
    require(catalog.keys() == CATALOG.keys() and not set(catalog).intersection(witness["source"]), "ownership")
    for k, v in catalog.items():
        require(v["execution"] == ("InstanceGlobals" if k == "html.parser" else "LegacySingleton") and
                v["deployed"] == "internal/compiler-sources/" + VERSION + "/" + CATALOG[k] and
                v["sha256"] == retained["deployed"][v["deployed"]], "catalog identity")
    legacy = {name for name, c in catalog.items() if c["execution"] == "LegacySingleton"}
    observed = []
    for tag in ("on", "repeat"):
        t = read(md, tag+".json")
        row = witness["runs"][tag]
        require(row["mapped"] == mappings and {row["html"]} == digests, "mapping")
        verify(t, row, t["definitions"], set(witness["source"]) | legacy)
        excluded = {d[0] for d in t["definitions"] if d[1] in legacy}
        observed.append(bill(t["rows"], t["main_bytes"], excluded))
    a, b = read(md, "on.json"), read(md, "repeat.json")
    if a["definitions"] != b["definitions"] or a["rows"] != b["rows"]:
        flags.append("markdown-site-drift")
    shared = sorted(set(batch["repeated"]).intersection(*(k["repeated"] for k in observed)))
    if not shared:
        flags.append("no-shared-repeated-method")
    if any(r["unpaired"] for r in [batch, *observed]):
        flags.append("unpaired")
    return dict(scope="successful typed CallMethod0..3 fallback only; subset, not additive",
                batch_parse_sites_over_64_whole_requests=batch, markdown_sites_over_module_root=observed,
                repeated_in_both=shared, unresolved=flags, dynamic_execution="unverified",
                cpu_time=None, promotion=False)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    result = report(root)
    print(json.dumps(result, indent=2))
    (root / "site-summary.json").write_text(json.dumps(result, indent=2))

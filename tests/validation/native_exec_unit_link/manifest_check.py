"""核对独立编译单元与真实源码、实际 PE 方法的对应，不把它当作附加模块。"""
import ast
import hashlib
import json
import sys
from pathlib import Path


def sources(path):
    result = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        first = node.args[0]
        if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
            continue
        try:
            suite = ast.parse(first.value)
        except SyntaxError:
            continue
        if any(isinstance(stmt, ast.FunctionDef) for stmt in suite.body):
            result.add(hashlib.sha256(first.value.encode()).hexdigest())
    assert len(result) == 2, result
    return result


def audit(doc, expected):
    assert doc["kind"] == "ryupy-native-aot-artifact"
    assert [m["name"] for m in doc["modules"]] == ["__main__"]
    assert [m["module_name"] for m in doc["sources"]] == ["__main__"]
    table = doc["compiled_exec_units"]
    assert table["schema"] == 1 and table["target_python"] == "3.12.13" and table["inherited_flags"] == 0
    units = table["units"]
    assert [u["id"] for u in units] == list(range(len(expected)))
    assert {u["source_sha256"] for u in units} == expected
    refs = [r for r in doc["emitted_delegate_references"] if r["role"] == "compiled_exec_init"]
    assert len(refs) == len(units)
    for unit in units:
        assert unit["init_slot"] >= 0 and unit["init"]["signature"]
        match = [r for r in refs if r["function_id"] == unit["function_id"] and r["target"] == unit["init"]]
        assert len(match) == 1 and match[0]["module_id"] is None and match[0]["class_id"] is None


if __name__ == "__main__":
    manifests = list(Path(sys.argv[1]).rglob("ryupy-artifact.json"))
    assert manifests, "本次输出缺少原生产物清单"
    expected = sources(Path(sys.argv[2]))
    for path in manifests:
        audit(json.loads(path.read_bytes()), expected)
    print("EXEC_UNITS_PROVENANCE_OK", len(manifests), *sorted(expected))

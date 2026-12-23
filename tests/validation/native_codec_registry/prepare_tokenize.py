"""仅由固定CP3.12.13读原文件并保留实际函数/依赖字节；生成品在CI临时目录，不提交。"""
import ast
import hashlib
import inspect
from pathlib import Path
import sys
import tokenize

assert sys.implementation.name == "cpython" and sys.version_info[:3] == (3,12,13)
output = Path(sys.argv[1])
consumer = Path(sys.argv[2]).read_bytes()
source = Path(inspect.getsourcefile(tokenize)).read_bytes()
lines = source.splitlines(keepends=True)
module = ast.parse(source)
pieces = []
found = set()
for node in module.body:
    key = None
    if isinstance(node, ast.ImportFrom) and node.module == "codecs":
        if {"lookup","BOM_UTF8"} <= {item.name for item in node.names}:
            key = "codecs"
    elif isinstance(node, ast.Import) and any(item.name == "re" for item in node.names):
        key = "re"
    elif isinstance(node, ast.Assign):
        targets = {x.id for x in node.targets if isinstance(x, ast.Name)}
        for name in ("cookie_re","blank_re"):
            if name in targets:
                key=name
    elif isinstance(node, ast.FunctionDef) and node.name in ("_get_normal_name","detect_encoding"):
        assert not node.decorator_list
        key = node.name
    if key:
        assert key not in found
        found.add(key)
        piece = b"".join(lines[node.lineno-1:node.end_lineno])
        assert piece in source
        if key in ("_get_normal_name","detect_encoding"):
            assert piece == inspect.getsource(getattr(tokenize,key)).encode()
        pieces.append(piece)
assert found == {"re","codecs","cookie_re","blank_re","_get_normal_name","detect_encoding"}, found
output.mkdir(parents=True,exist_ok=False)
payload=b"\n".join(pieces)+b"\n\n"+consumer
(output/"tokenize_slice.py").write_bytes(payload)
(output/"tokenize_oracle.py").write_bytes(b"from tokenize import detect_encoding\n"+consumer)
print("TOKENIZE_ORIGINAL", hashlib.sha256(source).hexdigest(), "SLICES", hashlib.sha256(b"\n".join(pieces)).hexdigest(), "INPUT", hashlib.sha256(payload).hexdigest())

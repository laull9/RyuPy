import sys, ast, pathlib, hashlib, runpy
root = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(root))
defs = {}
for path in sorted((root / "anyio").rglob("*.py")):
    data = path.read_bytes()
    for c in ast.walk(ast.parse(data)):
        if isinstance(c, ast.ClassDef) and any(ast.get_source_segment(data.decode(), d) == 'dataclass(eq=False)' for d in c.decorator_list):
            key = '.'.join(path.relative_to(root).with_suffix('').parts), c.name
            defs[key] = (c.lineno-1, [ast.unparse(b) for b in c.bases], hashlib.sha256(data).hexdigest())
assert len(defs) == 23 and all(b for _, b, _ in defs.values())
calls = {}
def probe(frame, event, arg):
    if event == 'call' and frame.f_code.co_name == '__init__':
        instance = frame.f_locals.get('self')
        cls = type(instance)
        key = cls.__module__, cls.__name__
        if key in defs:
            calls[key] = calls.get(key, 0) + 1
sys.setprofile(probe)
try:
    runpy.run_path(sys.argv[2], run_name="__main__")
finally:
    sys.setprofile(None)
print("source path iterator", defs["anyio._core._fileio", "_PathIterator"])
for mod, cls in sorted(calls):
    typ = getattr(sys.modules[mod], cls)
    print(mod, cls, calls[mod, cls], defs[mod, cls][:2], "__eq__" in vars(typ), "__hash__" in vars(typ))
print("anyio._core._fileio" in sys.modules)

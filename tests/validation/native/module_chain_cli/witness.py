# 独立 3.12.13 profile：只取原字节片段中确实调用的顶层函数和方法，不将合成帧误归属。
import ast
import collections
import json
from pathlib import Path
import runpy
import sys

source, output = map(Path, sys.argv[1:])
targets = {}
for node in ast.parse(source.read_bytes()).body:
    children = node.body if isinstance(node, ast.ClassDef) else [node]
    for fn in children:
        if isinstance(fn, ast.FunctionDef):
            name = fn.name if fn is node else node.name + "." + fn.name
            targets[name] = dict(module="__main__", file=source.name, qualname=name,
                                 first_line=fn.lineno, definition=fn.lineno, end=fn.end_lineno)
counts = collections.Counter()


def observe(frame, event, arg):
    code = frame.f_code
    if event == "call" and code.co_filename == str(source) and code.co_qualname in targets:
        if code.co_firstlineno != targets[code.co_qualname]["first_line"]:
            raise RuntimeError("定义不一致")
        counts[code.co_qualname] += 1


sys.setprofile(observe)
runpy.run_path(str(source), run_name="__main__")
sys.setprofile(None)
needed = {"_LazyDescr.__get__", "_LazyModule.__init__", "_LazyModule.__dir__",
          "_import_module", "MovedModule._resolve", "MovedModule.__init__"}
if not needed.issubset(counts):
    raise RuntimeError("缺原始方法进入证据")
output.write_text(json.dumps(dict(cp_modules=["__main__"],
    cp_witnesses=[dict(targets[k], calls=n) for k, n in counts.items()])))
